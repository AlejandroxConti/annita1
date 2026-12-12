#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/cache.h>
#include <stdint.h>
#include "fsl_cache.h"
#include "annita_link.h"

#ifndef SHM_BASE
#define SHM_BASE      0x202c0000u
#endif
#define SHM_MAGIC     (SHM_BASE + 0x00)
#define SHM_LEN       (SHM_BASE + 0x08)
#define SHM_SEQ       (SHM_BASE + 0x0C)
#define SHM_IDX       (SHM_BASE + 0x10)
#define SHM_CNT       (SHM_BASE + 0x14)   /* 6 x uint32: rx, or, fe, badcs(=badcrc), badlen, resync */
#define SHM_LNK       (SHM_BASE + 0x40)   /* 9 x uint32: badhdr badver badtype timeout seqgap seqdup seqreset maxgap_us last_seq */
#define SHM_BUF0      (SHM_BASE + 0x100)
#define SHM_BUF1      (SHM_BASE + 0x2100)
#define SHM_JPEG_MAX  8000u
#define SHM_MAGIC_V2  0xA5A5A5A7u         /* ping-pong layout + link protocol v2 counters */

#define LINK_GAP_TIMEOUT_MS  100u         /* abandon a frame if no byte arrives for this long */

#define W32(a) (*(volatile uint32_t *)(a))

enum { C_RX, C_OR, C_FE, C_BADCS, C_BADLEN, C_RESYNC, C_N };
static uint32_t cnt[C_N];
static link_parser_t lp;
static uint32_t maxgap_us;

static void publish_counters(void)
{
    cnt[C_RX] = lp.s.rx;
    cnt[C_BADCS] = lp.s.badcrc;
    cnt[C_BADLEN] = lp.s.badlen;
    for (int i = 0; i < C_N; i++) {
        W32(SHM_CNT + 4 * i) = cnt[i];
    }
    W32(SHM_LNK + 0) = lp.s.badhdr;
    W32(SHM_LNK + 4) = lp.s.badver;
    W32(SHM_LNK + 8) = lp.s.badtype;
    W32(SHM_LNK + 12) = lp.s.timeout;
    W32(SHM_LNK + 16) = lp.s.seqgap;
    W32(SHM_LNK + 20) = lp.s.seqdup;
    W32(SHM_LNK + 24) = lp.s.seqreset;
    W32(SHM_LNK + 28) = maxgap_us;
    W32(SHM_LNK + 32) = lp.last_seq;
    sys_cache_data_flush_range((void *)SHM_CNT, 4 * C_N);
    sys_cache_data_flush_range((void *)SHM_LNK, 36);
    L1CACHE_CleanInvalidateSystemCacheByRange((uint32_t)SHM_BASE, 0x80u);
    __DSB();
}

int main(void)
{
    const struct device *uart = DEVICE_DT_GET(DT_NODELABEL(lpuart5));

    if (!device_is_ready(uart)) {
        W32(SHM_MAGIC) = 0xDEAD0002u;
        sys_cache_data_flush_range((void *)SHM_MAGIC, 4);
        for (;;) { __asm volatile("nop"); }
    }

    W32(SHM_SEQ) = 0;
    W32(SHM_LEN) = 0;
    W32(SHM_IDX) = 0;
    link_init(&lp, (uint8_t *)SHM_BUF1, SHM_JPEG_MAX);   /* frames are received straight into the shared buffer */
    publish_counters();
    sys_cache_data_flush_range((void *)SHM_BASE, 0x20);
    W32(SHM_MAGIC) = SHM_MAGIC_V2;
    L1CACHE_CleanInvalidateSystemCacheByRange((uint32_t)SHM_BASE, 0x40u);
    __DSB();
    sys_cache_data_flush_range((void *)SHM_MAGIC, 4);

    uint32_t seq = 0;
    uint32_t pub = 0;                 /* buffer publicado */
    uint32_t ev_last = 0;
    const uint32_t hz = sys_clock_hw_cycles_per_sec();
    const uint32_t to_cyc = (hz / 1000u) * LINK_GAP_TIMEOUT_MS;
    uint32_t last = k_cycle_get_32();

    for (;;) {
        unsigned char c;

        int e = uart_err_check(uart);   /* limpia OR/FE/NF/PF */
        if (e) {
            if (e & UART_ERROR_OVERRUN) { cnt[C_OR]++; }
            if (e & (UART_ERROR_FRAMING | UART_ERROR_PARITY)) { cnt[C_FE]++; }
            cnt[C_RESYNC]++;
            lp.st = LINK_ST_SOF0;       /* a byte was lost or damaged: abandon the frame in progress */
            publish_counters();
        }

        if (uart_poll_in(uart, &c) != 0) {
            if (lp.st != LINK_ST_SOF0 && (uint32_t)(k_cycle_get_32() - last) > to_cyc) {
                link_timeout(&lp);
                publish_counters();
            }
            continue;
        }

        uint32_t now = k_cycle_get_32();

        if (lp.st != LINK_ST_SOF0) {    /* gap between bytes inside a frame */
            uint32_t us = (uint32_t)(((uint64_t)(now - last) * 1000000u) / hz);

            if (us > maxgap_us) { maxgap_us = us; }
        }
        last = now;

        if (link_feed(&lp, c)) {
            uint16_t frame_len = lp.len;

            sys_cache_data_flush_range((void *)lp.buf, frame_len);
            pub ^= 1u;                       /* el recien escrito pasa a publicado */
            W32(SHM_LEN) = frame_len;
            W32(SHM_IDX) = pub;
            publish_counters();
            sys_cache_data_flush_range((void *)SHM_LEN, 4);
            sys_cache_data_flush_range((void *)SHM_IDX, 4);
            /* 1) datos + metadatos a RAM antes de publicar seq */
            L1CACHE_CleanInvalidateSystemCacheByRange((uint32_t)SHM_BASE, 0x4200u);
            __DSB();
            seq++;
            W32(SHM_SEQ) = seq;              /* ultimo */
            sys_cache_data_flush_range((void *)SHM_SEQ, 4);
            /* 2) publicar seq */
            L1CACHE_CleanInvalidateSystemCacheByRange((uint32_t)SHM_BASE, 0x20u);
            __DSB();
            /* proximo frame va al otro buffer */
            lp.buf = (uint8_t *)(pub ? SHM_BUF0 : SHM_BUF1);
        }

        uint32_t ev = lp.s.badhdr + lp.s.badver + lp.s.badtype + lp.s.badlen +
                      lp.s.badcrc + lp.s.seqgap + lp.s.seqdup + lp.s.seqreset;

        if (ev != ev_last) {             /* a fault was detected: make the counters visible */
            ev_last = ev;
            publish_counters();
        }
    }
    return 0;
}
