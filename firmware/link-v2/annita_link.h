/*
 * ANNITA-1 link protocol v2 (ESP32 -> M4).  Single header, C99, no malloc, no hardware access.
 *
 *   AA 55 | VER | TYPE | SEQ(2,LE) | LEN(2,LE) | HCRC8 | PAYLOAD (LEN bytes) | CRC16(2,LE)
 *
 *   HCRC8 : CRC-8 (poly 0x07, init 0x00) over VER..LEN (6 bytes)
 *   CRC16 : CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) over VER..LEN and PAYLOAD
 *
 * The same header is used by the M4 parser, the ESP32 sketches (encoder) and the host tests.
 */
#ifndef ANNITA_LINK_H
#define ANNITA_LINK_H

#include <stdint.h>
#include <stddef.h>
#include <string.h>

#ifdef __cplusplus
extern "C" {
#endif

#define LINK_SOF0       0xAAu
#define LINK_SOF1       0x55u
#define LINK_VERSION    2u
#define LINK_TYPE_JPEG  1u
#define LINK_OVERHEAD   11u   /* 2 SOF + 6 header + 1 HCRC8 + 2 CRC16 */

static inline uint8_t link_crc8(const uint8_t *d, size_t n)
{
    uint8_t crc = 0;

    while (n--) {
        crc ^= *d++;
        for (int i = 0; i < 8; i++) {
            crc = (crc & 0x80u) ? (uint8_t)((crc << 1) ^ 0x07u) : (uint8_t)(crc << 1);
        }
    }
    return crc;
}

static inline uint16_t link_crc16(uint16_t crc, const uint8_t *d, size_t n)
{
    while (n--) {
        crc ^= (uint16_t)((uint16_t)(*d++) << 8);
        for (int i = 0; i < 8; i++) {
            crc = (crc & 0x8000u) ? (uint16_t)((crc << 1) ^ 0x1021u) : (uint16_t)(crc << 1);
        }
    }
    return crc;
}

/* Builds a frame into out (needs len + LINK_OVERHEAD bytes). Returns the total size. */
static inline size_t link_encode(uint8_t *out, uint8_t type, uint16_t seq,
                 const uint8_t *payload, uint16_t len)
{
    out[0] = LINK_SOF0; out[1] = LINK_SOF1;
    out[2] = LINK_VERSION; out[3] = type;
    out[4] = (uint8_t)(seq & 0xFFu); out[5] = (uint8_t)(seq >> 8);
    out[6] = (uint8_t)(len & 0xFFu); out[7] = (uint8_t)(len >> 8);
    out[8] = link_crc8(out + 2, 6);
    memcpy(out + 9, payload, len);
    uint16_t crc = link_crc16(0xFFFFu, out + 2, 6);

    crc = link_crc16(crc, payload, len);
    out[9 + len] = (uint8_t)(crc & 0xFFu);
    out[10 + len] = (uint8_t)(crc >> 8);
    return (size_t)len + LINK_OVERHEAD;
}

typedef struct {
    uint32_t rx;        /* bytes seen */
    uint32_t frames_ok; /* frames delivered */
    uint32_t badhdr;    /* header CRC8 failed */
    uint32_t badver;    /* valid header, unsupported version */
    uint32_t badtype;   /* valid header, unknown payload type */
    uint32_t badlen;    /* valid header, length 0 or above capacity */
    uint32_t badcrc;    /* payload CRC16 failed */
    uint32_t timeout;   /* frame abandoned by the inter-byte timeout */
    uint32_t seqgap;    /* frames the sender numbered but never arrived */
    uint32_t seqdup;    /* same sequence number twice in a row (frame dropped) */
    uint32_t seqreset;  /* sequence went backwards (sender restarted); frame accepted */
} link_stats_t;

enum { LINK_ST_SOF0, LINK_ST_SOF1, LINK_ST_HDR, LINK_ST_PAYLOAD, LINK_ST_CRC };

typedef struct {
    uint8_t st, pos;
    uint8_t hdr[7];
    uint16_t len, idx, crc, crcrx;
    uint8_t *buf;
    uint16_t cap;
    uint8_t have_seq;
    uint16_t last_seq;
    uint8_t type;       /* of the last delivered frame */
    uint16_t seq;       /* of the last delivered frame */
    link_stats_t s;
} link_parser_t;

static inline void link_init(link_parser_t *p, uint8_t *buf, uint16_t cap)
{
    memset(p, 0, sizeof(*p));
    p->buf = buf;
    p->cap = cap;
}

/* Call when no byte arrived for the inter-byte timeout while a frame was in progress. */
static inline void link_timeout(link_parser_t *p)
{
    if (p->st != LINK_ST_SOF0) {
        p->s.timeout++;
        p->st = LINK_ST_SOF0;
    }
}

static inline int link_step(link_parser_t *p, uint8_t c);

/* A header was rejected: the 7 bytes after "AA 55" may hide the start of a real frame
 * (the "AA 55" was a false lock, or the header was damaged). Rescan them. */
static inline void link_rescan(link_parser_t *p)
{
    uint8_t tmp[7];

    memcpy(tmp, p->hdr, 7);
    p->st = LINK_ST_SOF0;
    for (int i = 0; i < 7; i++) { (void)link_step(p, tmp[i]); }
}

static inline int link_step(link_parser_t *p, uint8_t c)
{
    switch (p->st) {
    case LINK_ST_SOF0:
        if (c == LINK_SOF0) { p->st = LINK_ST_SOF1; }
        return 0;
    case LINK_ST_SOF1:
        if (c == LINK_SOF1) { p->st = LINK_ST_HDR; p->pos = 0; }
        else if (c != LINK_SOF0) { p->st = LINK_ST_SOF0; }
        return 0;
    case LINK_ST_HDR:
        p->hdr[p->pos++] = c;
        if (p->pos < 7) { return 0; }
        p->len = (uint16_t)(p->hdr[4] | ((uint16_t)p->hdr[5] << 8));
        if (link_crc8(p->hdr, 6) != p->hdr[6]) { p->s.badhdr++; link_rescan(p); return 0; }
        if (p->hdr[0] != LINK_VERSION) { p->s.badver++; link_rescan(p); return 0; }
        if (p->hdr[1] != LINK_TYPE_JPEG) { p->s.badtype++; link_rescan(p); return 0; }
        if (p->len == 0 || p->len > p->cap) { p->s.badlen++; link_rescan(p); return 0; }
        p->crc = link_crc16(0xFFFFu, p->hdr, 6);
        p->idx = 0;
        p->st = LINK_ST_PAYLOAD;
        return 0;
    case LINK_ST_PAYLOAD:
        p->buf[p->idx++] = c;
        p->crc = link_crc16(p->crc, &c, 1);
        if (p->idx >= p->len) { p->st = LINK_ST_CRC; p->pos = 0; p->crcrx = 0; }
        return 0;
    default: /* LINK_ST_CRC */
        p->crcrx |= (uint16_t)((uint16_t)c << (8 * p->pos));
        if (++p->pos < 2) { return 0; }
        p->st = LINK_ST_SOF0;
        if (p->crcrx != p->crc) { p->s.badcrc++; return 0; }
        {
            uint16_t seq = (uint16_t)(p->hdr[2] | ((uint16_t)p->hdr[3] << 8));

            if (p->have_seq) {
                uint16_t d = (uint16_t)(seq - p->last_seq);

                if (d == 0) { p->s.seqdup++; return 0; }
                if (d >= 0x8000u) { p->s.seqreset++; }
                else if (d > 1) { p->s.seqgap += (uint32_t)(d - 1); }
            }
            p->have_seq = 1;
            p->last_seq = seq;
            p->seq = seq;
            p->type = p->hdr[1];
            p->s.frames_ok++;
            return 1;   /* p->buf[0..p->len) holds a verified payload */
        }
    }
}

/* Feed one received byte. Returns 1 when a verified frame is ready (buf, len, type, seq). */
static inline int link_feed(link_parser_t *p, uint8_t c)
{
    p->s.rx++;
    return link_step(p, c);
}

#ifdef __cplusplus
}
#endif
#endif /* ANNITA_LINK_H */
