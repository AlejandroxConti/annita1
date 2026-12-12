#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "tjpgd.h"

typedef struct { uint8_t *data; size_t size, pos; } src_t;
static uint16_t out[64 * 64];
static uint8_t pool[16384];

static size_t in_fn(JDEC *jd, uint8_t *buf, size_t n)
{
	src_t *s = (src_t *)jd->device;
	size_t avail = s->size - s->pos;
	if (n > avail) n = avail;
	if (buf) memcpy(buf, s->data + s->pos, n);
	s->pos += n;
	return n;
}

static int out_fn(JDEC *jd, void *bmp, JRECT *r)
{
	uint16_t *src = (uint16_t *)bmp;
	unsigned bw = r->right - r->left + 1;
	(void)jd;
	for (unsigned y = r->top; y <= r->bottom && y < 64; y++)
		for (unsigned x = r->left; x <= r->right && x < 64; x++)
			out[y * 64 + x] = src[(y - r->top) * bw + (x - r->left)];
	return 1;
}

int main(int argc, char **argv)
{
	if (argc < 3) { fprintf(stderr, "uso: %s outdir a.jpg b.jpg ...\n", argv[0]); return 2; }
	for (int k = 2; k < argc; k++) {
		FILE *f = fopen(argv[k], "rb");
		if (!f) { perror(argv[k]); return 1; }
		fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
		uint8_t *buf = malloc(n);
		if (fread(buf, 1, n, f) != (size_t)n) { fprintf(stderr, "lectura corta\n"); return 1; }
		fclose(f);
		src_t s = { buf, (size_t)n, 0 };
		JDEC jd;
		memset(out, 0, sizeof(out));
		JRESULT r1 = jd_prepare(&jd, in_fn, pool, sizeof(pool), &s); unsigned sw = jd.swap; jd.swap = 0;
		printf("%s: prepare=%d %ux%u swap=%u", argv[k], (int)r1, jd.width, jd.height, sw);
		JRESULT r2 = jd_decomp(&jd, out_fn, 0);
		printf(" decomp=%d\n", (int)r2);
		const char *base = strrchr(argv[k], '/'); base = base ? base + 1 : argv[k];
		char path[512];
		snprintf(path, sizeof(path), "%s/%s.rgb565", argv[1], base);
		FILE *o = fopen(path, "wb");
		if (!o) { perror(path); return 1; }
		fwrite(out, sizeof(uint16_t), 64 * 64, o);
		fclose(o);
		free(buf);
	}
	return 0;
}
