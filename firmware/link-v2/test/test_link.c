/* Host tests for annita_link.h: protocol v1 (XOR8, as in the current M4) vs v2 (CRC16) under injected faults.
 * Build: gcc -O2 -Wall -Wextra -I.. test_link.c -o test_link && ./test_link [trials]   */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "annita_link.h"

#define CAP 8000u
static uint64_t rs = 0x9E3779B97F4A7C15ull;
static uint32_t rnd(void) { rs ^= rs << 13; rs ^= rs >> 7; rs ^= rs << 17; return (uint32_t)(rs >> 16); }
static uint32_t rr(uint32_t lo, uint32_t hi) { return lo + rnd() % (hi - lo + 1); }

/* ---- reference parser v1: same logic as firmware/m4-acquisition/src/main.c ---- */
typedef struct { int st; uint16_t len, idx; uint8_t cs; uint8_t buf[CAP + 16]; } v1_t;
static int v1_feed(v1_t *p, uint8_t c)
{
    switch (p->st) {
    case 0: if (c == 0xAA) p->st = 1; return 0;
    case 1: p->st = (c == 0x55) ? 2 : 0; return 0;
    case 2: p->len = c; p->st = 3; return 0;
    case 3: p->len |= (uint16_t)c << 8;
        if (p->len == 0 || p->len > CAP) { p->st = 0; } else { p->idx = 0; p->cs = 0; p->st = 4; }
        return 0;
    case 4: p->buf[p->idx++] = c; p->cs ^= c; if (p->idx >= p->len) p->st = 5; return 0;
    default: p->st = 0; return c == p->cs;
    }
}
static size_t v1_encode(uint8_t *o, const uint8_t *pl, uint16_t len)
{
    uint8_t cs = 0;
    o[0] = 0xAA; o[1] = 0x55; o[2] = len & 255; o[3] = len >> 8;
    memcpy(o + 4, pl, len);
    for (int i = 0; i < len; i++) cs ^= pl[i];
    o[4 + len] = cs;
    return (size_t)len + 5;
}

/* ---- buffers ---- */



static int same(const uint8_t *a, uint16_t la, const uint8_t *b, uint16_t lb) { return la == lb && memcmp(a, b, la) == 0; }

/* Faults act on one encoded frame (f, n bytes) with offsets of its payload region [po, po+pl). */
typedef enum { F_BIT1, F_BURST, F_RANDB, F_SWAP, F_DROP, F_INS, F_TRUNC, F_HDRBIT, F_NOISE, F_N } fault_t;
static const char *fname[F_N] = {"1 bit en payload", "rafaga 2-16 B", "1-4 bytes al azar", "2 bytes adyacentes permutados",
    "1 byte perdido", "1 byte insertado", "trama truncada", "1 bit en el encabezado", "ruido entre tramas (sin dano)"};

static size_t apply(fault_t k, uint8_t *f, size_t n, size_t po, size_t pl)
{
    size_t i, j;
    switch (k) {
    case F_BIT1: i = po + rnd() % pl; f[i] ^= 1u << (rnd() & 7); break;
    case F_BURST: { size_t l = rr(2, 16); if (l > pl) l = pl; i = po + rnd() % (pl - l + 1);
        for (j = 0; j < l; j++) f[i + j] ^= (uint8_t)rr(1, 255); } break;
    case F_RANDB: { int c = rr(1, 4); while (c--) { i = po + rnd() % pl; f[i] = (uint8_t)rnd(); } } break;
    case F_SWAP: for (int t = 0; t < 50; t++) { i = po + rnd() % (pl - 1); if (f[i] != f[i + 1]) { uint8_t x = f[i]; f[i] = f[i + 1]; f[i + 1] = x; break; } } break;
    case F_DROP: i = po + rnd() % pl; memmove(f + i, f + i + 1, n - i - 1); return n - 1;
    case F_INS: i = po + rnd() % pl; memmove(f + i + 1, f + i, n - i); f[i] = (uint8_t)rnd(); return n + 1;
    case F_TRUNC: return po + rnd() % (pl);
    case F_HDRBIT: i = rnd() % po; f[i] ^= 1u << (rnd() & 7); break;
    default: break;
    }
    return n;
}

static uint8_t PA[2000], PB[2000], PC[2000];
static uint8_t fa[3000], fb[3000], fc[3000];

typedef struct { long trials, silent, lostAC, lostB, delivered_B_ok; } agg_t;

static void run(int proto, fault_t k, long trials, agg_t *ag)
{
    static v1_t p1; static link_parser_t p2; static uint8_t b2[CAP + 16];
    memset(ag, 0, sizeof(*ag));
    for (long t = 0; t < trials; t++) {
        uint16_t la = rr(100, 1500), lb = rr(100, 1500), lc = rr(100, 1500);
        for (int i = 0; i < la; i++) PA[i] = rnd();
        for (int i = 0; i < lb; i++) PB[i] = rnd();
        for (int i = 0; i < lc; i++) PC[i] = rnd();
        size_t na, nb, nc, po;
        if (proto == 1) { na = v1_encode(fa, PA, la); nb = v1_encode(fb, PB, lb); nc = v1_encode(fc, PC, lc); po = 4; }
        else { na = link_encode(fa, 1, 10, PA, la); nb = link_encode(fb, 1, 11, PB, lb); nc = link_encode(fc, 1, 12, PC, lc); po = 9; }
        size_t nb2 = nb;
        if (k != F_NOISE) nb2 = apply(k, fb, nb, po, lb);
        memset(&p1, 0, sizeof p1); link_init(&p2, b2, CAP);
        int gotA = 0, gotB = 0, gotC = 0, silent = 0;
        struct { const uint8_t *d; size_t n; } seg[3] = {{fa, na}, {fb, nb2}, {fc, nc}};
        for (int s = 0; s < 3; s++) {
            if (s == 1 && k == F_NOISE) { /* 1..50 bytes of garbage before B */
                int g = rr(1, 50);
                for (int i = 0; i < g; i++) {
                    uint8_t c = rnd(); if (rnd() % 8 == 0) c = (rnd() & 1) ? 0xAA : 0x55;
                    int r = proto == 1 ? v1_feed(&p1, c) : link_feed(&p2, c);
                    (void)r;
                }
            }
            for (size_t i = 0; i < seg[s].n; i++) {
                int r; const uint8_t *pl; uint16_t l;
                if (proto == 1) { r = v1_feed(&p1, seg[s].d[i]); pl = p1.buf; l = p1.len; }
                else { r = link_feed(&p2, seg[s].d[i]); pl = p2.buf; l = p2.len; }
                if (r) {
                    if (same(pl, l, PA, la)) gotA = 1; else if (same(pl, l, PB, lb)) gotB = 1;
                    else if (same(pl, l, PC, lc)) gotC = 1; else silent = 1;
                }
            }
            if (proto == 2) link_timeout(&p2);   /* 2 s of silence between frames */
        }
        ag->trials++; ag->silent += silent; ag->lostAC += !(gotA && gotC);
        ag->lostB += (k == F_NOISE) ? !gotB : 0; ag->delivered_B_ok += gotB;
    }
}

static int fails;
#define CHECK(c, msg) do { if (!(c)) { printf("FALLO: %s\n", msg); fails++; } } while (0)

int main(int argc, char **argv)
{
    long trials = argc > 1 ? atol(argv[1]) : 20000;

    /* 1. vectores de prueba conocidos */
    CHECK(link_crc16(0xFFFF, (const uint8_t *)"123456789", 9) == 0x29B1, "CRC-16/CCITT-FALSE '123456789' = 0x29B1");
    CHECK(link_crc8((const uint8_t *)"123456789", 9) == 0xF4, "CRC-8 (poly 0x07) '123456789' = 0xF4");

    /* 2. ida y vuelta, todas las longitudes limite */
    {
        static uint8_t pl[CAP], fr[CAP + 16], buf[CAP + 16]; link_parser_t p; int ok = 1;
        uint16_t lens[] = {1, 2, 255, 256, 257, 1500, 7999, 8000};
        link_init(&p, buf, CAP);
        for (unsigned k = 0; k < sizeof lens / sizeof *lens; k++) {
            for (int i = 0; i < lens[k]; i++) pl[i] = rnd();
            size_t n = link_encode(fr, 1, (uint16_t)k, pl, lens[k]); int got = 0;
            for (size_t i = 0; i < n; i++) if (link_feed(&p, fr[i])) got = 1;
            ok &= got && same(p.buf, p.len, pl, lens[k]);
        }
        CHECK(ok && p.s.frames_ok == 8 && p.s.seqgap == 0, "ida y vuelta de 8 longitudes, secuencia contigua");
    }

    /* 3. exhaustivo: cada bit de una trama v2 de 64 B de payload, uno por uno */
    {
        static uint8_t pl[64], fr[128], buf[CAP + 16]; size_t n; int bad = 0, accepted_wrong = 0;
        for (int i = 0; i < 64; i++) pl[i] = rnd();
        n = link_encode(fr, 1, 5, pl, 64);
        for (size_t bit = 0; bit < n * 8; bit++) {
            link_parser_t p; link_init(&p, buf, CAP); fr[bit / 8] ^= 1u << (bit % 8);
            for (size_t i = 0; i < n; i++) if (link_feed(&p, fr[i])) { if (!same(p.buf, p.len, pl, 64)) accepted_wrong++; else bad++; }
            fr[bit / 8] ^= 1u << (bit % 8);
        }
        printf("exhaustivo: %zu volteos de 1 bit en una trama v2; aceptadas con dato alterado: %d; aceptadas intactas: %d\n", n * 8, accepted_wrong, bad);
        CHECK(accepted_wrong == 0, "ningun volteo de 1 bit produce un dato alterado aceptado");
    }

    /* 4. secuencia: huecos, duplicado, reinicio del emisor */
    {
        static uint8_t pl[10] = {1, 2, 3}, fr[32], buf[64]; link_parser_t p; link_init(&p, buf, 64);
        uint16_t seqs[] = {100, 101, 104, 104, 105, 3, 4}; 
        for (unsigned k = 0; k < sizeof seqs / sizeof *seqs; k++) {
            size_t n = link_encode(fr, 1, seqs[k], pl, 10);
            for (size_t i = 0; i < n; i++) link_feed(&p, fr[i]);
        }
        CHECK(p.s.seqgap == 2 && p.s.seqdup == 1 && p.s.seqreset == 1 && p.s.frames_ok == 6, "secuencia: 2 perdidas, 1 duplicado, 1 reinicio");
        uint16_t w[] = {65534, 65535, 0, 1}; link_init(&p, buf, 64);
        for (unsigned k = 0; k < 4; k++) { size_t n = link_encode(fr, 1, w[k], pl, 10); for (size_t i = 0; i < n; i++) link_feed(&p, fr[i]); }
        CHECK(p.s.seqgap == 0 && p.s.seqreset == 0 && p.s.frames_ok == 4, "secuencia: el paso 65535 -> 0 no cuenta como hueco");
    }

    /* 5. fuzz: bytes al azar; el parser no escribe fuera de su buffer ni acepta tramas inventadas */
    {
        static uint8_t buf[CAP + 64]; link_parser_t p; link_init(&p, buf + 32, CAP);
        memset(buf, 0xA7, sizeof buf);
        for (long i = 0; i < 50000000L; i++) { uint8_t c = rnd(); if (rnd() % 16 == 0) c = (rnd() & 1) ? 0xAA : 0x55; link_feed(&p, c); }
        int guards = 1; for (int i = 0; i < 32; i++) guards &= buf[i] == 0xA7 && buf[32 + CAP + i] == 0xA7;
        printf("fuzz: 50 M bytes al azar -> tramas aceptadas: %u (badhdr %u, badcrc %u)\n", p.s.frames_ok, p.s.badhdr, p.s.badcrc);
        CHECK(guards, "sin escrituras fuera del buffer");
        CHECK(p.s.frames_ok == 0, "ninguna trama inventada aceptada en 50 M de bytes al azar");
    }

    /* 6. campana de fallas: v1 (XOR8, M4 actual) contra v2 */
    printf("\ncampana (%ld pruebas por celda; 3 tramas A,B,C; la falla actua sobre B)\n", trials);
    printf("%-30s | %-26s | %-26s\n", "falla", "v1 XOR8: corrupto/perdidas A|C", "v2 CRC16: corrupto/perdidas A|C");
    for (int k = 0; k < F_N; k++) {
        agg_t a1, a2; run(1, (fault_t)k, trials, &a1); run(2, (fault_t)k, trials, &a2);
        printf("%-30s | %7ld / %7ld        | %7ld / %7ld", fname[k], a1.silent, a1.lostAC, a2.silent, a2.lostAC);
        if (k == F_NOISE) printf("   (B perdida: v1 %ld, v2 %ld)", a1.lostB, a2.lostB);
        printf("\n");
        CHECK(a2.silent == 0, "v2: dato corrupto aceptado");
    }
    puts(fails ? "\nRESULTADO: HAY FALLOS" : "\nRESULTADO: TODO OK");
    return fails != 0;
}
