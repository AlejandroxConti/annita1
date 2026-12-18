#ifndef TINYML_CLASSIFIER_H_
#define TINYML_CLASSIFIER_H_

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

int tinyml_init(void);
int tinyml_classify_cloud(const uint16_t *rgb565_buf, uint16_t w, uint16_t h,
				float *cloud_prob_out);

#ifdef __cplusplus
}
#endif

#endif
