/* FP32 batched MLP with optional cache blocking.
 * Compiles three ways: -DTILE=0 (unblocked), -DTILE=8, -DTILE=16.
 * Each layer is a batch GEMM over all samples at once so tiling has
 * matrix dimensions to work with:
 *   layer 1: 32 x 128  @  128 x 64
 *   layer 2: 32 x 64   @  64 x 10
 * gem5 statistics cover only the inference loop.
 */

#include "mlp_common.h"

#ifndef TILE
#define TILE 0
#endif

static float w1[HIDDEN][INPUTS];
static float b1[HIDDEN];
static float w2[CLASSES][HIDDEN];
static float b2[CLASSES];
static float x[BATCH][INPUTS];
static float hidden[BATCH][HIDDEN];
static float logits[BATCH][CLASSES];
static int preds[BATCH];

#if TILE == 0

static __attribute__((noinline)) void forward_batch(void)
{
    for (int b = 0; b < BATCH; b++) {
        for (int h = 0; h < HIDDEN; h++) {
            float sum = b1[h];
            for (int i = 0; i < INPUTS; i++) {
                sum += x[b][i] * w1[h][i];
            }
            hidden[b][h] = sum > 0.0f ? sum : 0.0f;
        }
        for (int c = 0; c < CLASSES; c++) {
            float sum = b2[c];
            for (int h = 0; h < HIDDEN; h++) {
                sum += hidden[b][h] * w2[c][h];
            }
            logits[b][c] = sum;
        }
    }
}

#else

static int min_int(int a, int b)
{
    return a < b ? a : b;
}

static __attribute__((noinline)) void forward_batch(void)
{
    /* Layer 1: initialize with bias, then accumulate tiled panels of K. */
    for (int b = 0; b < BATCH; b++) {
        for (int h = 0; h < HIDDEN; h++) {
            hidden[b][h] = b1[h];
        }
    }
    for (int ii = 0; ii < INPUTS; ii += TILE) {
        int i_end = min_int(ii + TILE, INPUTS);
        for (int bb = 0; bb < BATCH; bb += TILE) {
            int b_end = min_int(bb + TILE, BATCH);
            for (int hh = 0; hh < HIDDEN; hh += TILE) {
                int h_end = min_int(hh + TILE, HIDDEN);
                for (int b = bb; b < b_end; b++) {
                    for (int h = hh; h < h_end; h++) {
                        float sum = hidden[b][h];
                        for (int i = ii; i < i_end; i++) {
                            sum += x[b][i] * w1[h][i];
                        }
                        hidden[b][h] = sum;
                    }
                }
            }
        }
    }
    for (int b = 0; b < BATCH; b++) {
        for (int h = 0; h < HIDDEN; h++) {
            if (hidden[b][h] < 0.0f) {
                hidden[b][h] = 0.0f;
            }
        }
    }

    /* Layer 2: same pattern; CLASSES=10 needs a partial tile. */
    for (int b = 0; b < BATCH; b++) {
        for (int c = 0; c < CLASSES; c++) {
            logits[b][c] = b2[c];
        }
    }
    for (int hh = 0; hh < HIDDEN; hh += TILE) {
        int h_end = min_int(hh + TILE, HIDDEN);
        for (int bb = 0; bb < BATCH; bb += TILE) {
            int b_end = min_int(bb + TILE, BATCH);
            for (int cc = 0; cc < CLASSES; cc += TILE) {
                int c_end = min_int(cc + TILE, CLASSES);
                for (int b = bb; b < b_end; b++) {
                    for (int c = cc; c < c_end; c++) {
                        float sum = logits[b][c];
                        for (int h = hh; h < h_end; h++) {
                            sum += hidden[b][h] * w2[c][h];
                        }
                        logits[b][c] = sum;
                    }
                }
            }
        }
    }
}

#endif

static void predict(void)
{
    for (int b = 0; b < BATCH; b++) {
        int pred = 0;
        for (int c = 1; c < CLASSES; c++) {
            if (logits[b][c] > logits[b][pred]) {
                pred = c;
            }
        }
        preds[b] = pred;
    }
}

int main(void)
{
    uint32_t checksum = 0;
    char label[32];

    generate_fp32_model(w1, b1, w2, b2, x);

    m5_reset_stats(0, 0);
    for (int it = 0; it < ITERS; it++) {
        forward_batch();
        predict();
        for (int s = 0; s < BATCH; s++) {
            checksum = checksum * 31u + (uint32_t)preds[s];
        }
    }
    m5_dump_stats(0, 0);

    snprintf(label, sizeof(label), "fp32-block TILE=%d", TILE);
    print_header(label);
    for (int s = 0; s < BATCH; s++) {
        print_sample(s, preds[s], logits[s]);
    }
    print_footer(checksum);
    return 0;
}
