#ifndef MLP_COMMON_H
#define MLP_COMMON_H

/* Shared model, dataset, and output format for mlp_fp32.c and mlp_int8.c.
 * Both guests generate the same FP32 parameters and inputs from a fixed
 * seed, so the only difference between them is the numerical representation.
 */

#include <stdint.h>
#include <stdio.h>

#ifdef NATIVE
/* m5ops are illegal instructions outside gem5. */
#define m5_reset_stats(delay, period) ((void)0)
#define m5_dump_stats(delay, period) ((void)0)
#else
#include <gem5/m5ops.h>
#endif

#define INPUTS 128
#define HIDDEN 64
#define CLASSES 10

#ifndef BATCH
#define BATCH 32
#endif

#ifndef ITERS
#define ITERS 10
#endif

#define SEED 0x5eed2026u

/* Xavier-uniform limits, sqrt(6 / (fan_in + fan_out)). */
#define W1_LIMIT 0.17677670f /* 128 -> 64 */
#define W2_LIMIT 0.28474739f /* 64 -> 10 */
#define BIAS_LIMIT 0.1f

static uint32_t lcg_state = SEED;

/* Uniform in [0, 1) from the top 24 bits of a 32-bit LCG. */
static float lcg_unit(void)
{
    lcg_state = lcg_state * 1664525u + 1013904223u;
    return (float)(lcg_state >> 8) * (1.0f / 16777216.0f);
}

static float lcg_symmetric(float limit)
{
    return (2.0f * lcg_unit() - 1.0f) * limit;
}

/* Fills the FP32 reference model and the input batch. Inputs are in [0, 1),
 * like normalized sensor or pixel values. */
static void generate_fp32_model(float w1[HIDDEN][INPUTS], float b1[HIDDEN],
                                float w2[CLASSES][HIDDEN], float b2[CLASSES],
                                float x[BATCH][INPUTS])
{
    lcg_state = SEED;
    for (int h = 0; h < HIDDEN; h++) {
        for (int i = 0; i < INPUTS; i++) {
            w1[h][i] = lcg_symmetric(W1_LIMIT);
        }
        b1[h] = lcg_symmetric(BIAS_LIMIT);
    }
    for (int c = 0; c < CLASSES; c++) {
        for (int h = 0; h < HIDDEN; h++) {
            w2[c][h] = lcg_symmetric(W2_LIMIT);
        }
        b2[c] = lcg_symmetric(BIAS_LIMIT);
    }
    for (int s = 0; s < BATCH; s++) {
        for (int i = 0; i < INPUTS; i++) {
            x[s][i] = lcg_unit();
        }
    }
}

static void print_header(const char *precision)
{
    printf("%s %d %d %d batch %d iters %d\n", precision, INPUTS, HIDDEN,
           CLASSES, BATCH, ITERS);
}

/* One line per sample: the guest's predicted class and its logits in real
 * (dequantized) units. */
static void print_sample(int sample, int pred, const float logits[CLASSES])
{
    printf("sample %d pred %d logits", sample, pred);
    for (int c = 0; c < CLASSES; c++) {
        printf(" %.6f", logits[c]);
    }
    printf("\n");
}

static void print_footer(uint32_t checksum)
{
    printf("checksum %u\n", checksum);
    printf("done\n");
}

#endif
