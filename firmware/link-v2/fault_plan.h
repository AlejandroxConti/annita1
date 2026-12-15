/*
 * Deterministic fault plan for the link-v2 campaign. Used by the ESP32 fault sketch and by the host tool
 * test/fault_expect.c, so both build exactly the same damaged byte stream.
 *
 * Frame k (0-based) is damaged when k % PLAN_PERIOD == PLAN_PERIOD - 1; the kind cycles through PLAN_NKINDS.
 */
#ifndef FAULT_PLAN_H
#define FAULT_PLAN_H

#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include "annita_link.h"

#define PLAN_PERIOD     5
#define PLAN_NKINDS     6
#define PLAN_NOISE_LEN  8
#define PLAN_EXTRA      16   /* spare bytes the caller must allocate after the frame */

enum { PF_NONE = -1, PF_BIT, PF_BURST, PF_DROP, PF_INSERT, PF_TRUNC, PF_NOISE };

static inline const char *plan_name(int kind)
{
    static const char *const names[PLAN_NKINDS] = {"bit", "burst", "drop", "insert", "trunc", "noise"};

    return (kind >= 0 && kind < PLAN_NKINDS) ? names[kind] : "none";
}

static inline int plan_kind(unsigned k)
{
    return (k % PLAN_PERIOD == PLAN_PERIOD - 1) ? (int)((k / PLAN_PERIOD) % PLAN_NKINDS) : PF_NONE;
}

/* f holds a frame of n bytes built by link_encode(); returns the number of bytes to send. */
static inline size_t plan_apply(int kind, uint8_t *f, size_t n)
{
    static const uint8_t noise[PLAN_NOISE_LEN] = {0x11, 0xAA, 0x55, 0x02, 0x01, 0x99, 0xAA, 0x55};
    const size_t po = 9, len = n - LINK_OVERHEAD, mid = po + len / 2;

    switch (kind) {
    case PF_BIT:    f[mid] ^= 0x10; return n;                                  /* 1 bit flipped in the payload */
    case PF_BURST:  for (int i = 0; i < 4; i++) { f[po + len / 3 + i] ^= 0xA5; } return n;   /* 4-byte burst */
    case PF_DROP:   memmove(f + mid, f + mid + 1, n - mid - 1); return n - 1;  /* one byte lost */
    case PF_INSERT: memmove(f + mid + 1, f + mid, n - mid); f[mid] = 0x5A; return n + 1;     /* one byte added */
    case PF_TRUNC:  return mid;                                                /* frame cut in half */
    case PF_NOISE:  memmove(f + PLAN_NOISE_LEN, f, n); memcpy(f, noise, PLAN_NOISE_LEN); return n + PLAN_NOISE_LEN;
    default:        return n;
    }
}

#endif /* FAULT_PLAN_H */
