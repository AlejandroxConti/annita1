/* Computes, on the PC, what the M4 counters must show after the fault campaign.
 * Build: gcc -O2 -Wall -Wextra -I.. fault_expect.c -o fault_expect
 * Use:   ./fault_expect DIRECTORY LIST            (LIST has lines like /s00000.jpg)            */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../fault_plan.h"

#define CAP 8000u

int main(int argc, char **argv)
{
    static uint8_t jpg[CAP + 1], fr[CAP + LINK_OVERHEAD + PLAN_EXTRA], pbuf[CAP];
    static int delivered[100000];
    char line[512], path[1024];
    unsigned k = 0, nd = 0, silent = 0, kinds[PLAN_NKINDS] = {0};
    uint64_t rx = 0;
    link_parser_t p;

    if (argc < 3) { fprintf(stderr, "uso: fault_expect DIRECTORIO LISTA [guion.txt]\n"); return 2; }
    FILE *lf = fopen(argv[2], "r");
    FILE *sf = argc > 3 ? fopen(argv[3], "w") : NULL;

    if (!lf) { perror("lista"); return 2; }
    link_init(&p, pbuf, CAP);
    while (fgets(line, sizeof line, lf)) {
        line[strcspn(line, "\r\n")] = 0;
        if (!line[0]) { continue; }
        snprintf(path, sizeof path, "%s%s", argv[1], line);
        FILE *f = fopen(path, "rb");

        if (!f) { fprintf(stderr, "no se puede abrir %s\n", path); return 2; }
        size_t n = fread(jpg, 1, CAP + 1, f);

        fclose(f);
        if (n == 0 || n > CAP) { fprintf(stderr, "tamano fuera de rango en %s: %zu\n", path, n); return 3; }
        size_t fn = link_encode(fr, LINK_TYPE_JPEG, (uint16_t)k, jpg, (uint16_t)n);
        int kind = plan_kind(k);

        if (kind >= 0) { kinds[kind]++; }
        size_t fs = plan_apply(kind, fr, fn);

        for (size_t i = 0; i < fs; i++) {
            if (sf) { fprintf(sf, "%d\n", fr[i]); }
            if (link_feed(&p, fr[i])) {
                if (p.len != n || memcmp(p.buf, jpg, n) != 0) { silent++; }
                delivered[nd++] = (int)p.seq;
            }
        }
        rx += fs;
        link_timeout(&p);                 /* 2 s of silence before the next frame */
        if (sf) { fprintf(sf, "-1\n"); }
        k++;
    }
    printf("EXPECT frames_sent %u\n", k);
    printf("EXPECT rx %llu\n", (unsigned long long)rx);
    printf("EXPECT frames_ok %u\n", p.s.frames_ok);
    printf("EXPECT badcs %u\nEXPECT badlen %u\nEXPECT badhdr %u\nEXPECT badver %u\nEXPECT badtype %u\n",
           p.s.badcrc, p.s.badlen, p.s.badhdr, p.s.badver, p.s.badtype);
    printf("EXPECT timeout %u\nEXPECT seqgap %u\nEXPECT seqdup %u\nEXPECT seqreset %u\n",
           p.s.timeout, p.s.seqgap, p.s.seqdup, p.s.seqreset);
    printf("EXPECT silent_corruption %u\n", silent);
    for (int i = 0; i < PLAN_NKINDS; i++) { printf("KIND %s %u\n", plan_name(i), kinds[i]); }
    printf("DELIVERED");
    for (unsigned i = 0; i < nd; i++) { printf(" %d", delivered[i]); }
    printf("\n");
    return 0;
}
