/* FP32 reference: 128-64-10 MLP over a batch of inputs, repeated ITERS times.
 * gem5 statistics are reset before and dumped after the inference loop, so
 * setup and output are not measured.
 * Weights: (128 * 64) + (64 * 10) = 8832 floats, 35328 bytes.
 */

#include "mlp_common.h"

static float w1[HIDDEN][INPUTS];
static float b1[HIDDEN];
static float w2[CLASSES][HIDDEN];
static float b2[CLASSES];
static float x[BATCH][INPUTS];
static float logits[BATCH][CLASSES];
static int preds[BATCH];

static __attribute__((noinline)) int forward(const float in[INPUTS],
                                             float out[CLASSES])
{
    float hidden[HIDDEN];
    int pred = 0;

    for (int h = 0; h < HIDDEN; h++) {
        float sum = b1[h];
        for (int i = 0; i < INPUTS; i++) {
            sum += in[i] * w1[h][i];
        }
        hidden[h] = sum > 0.0f ? sum : 0.0f;
    }

    for (int c = 0; c < CLASSES; c++) {
        float sum = b2[c];
        for (int h = 0; h < HIDDEN; h++) {
            sum += hidden[h] * w2[c][h];
        }
        out[c] = sum;
        if (out[c] > out[pred]) {
            pred = c;
        }
    }
    return pred;
}

int main(void)
{
    uint32_t checksum = 0;

    generate_fp32_model(w1, b1, w2, b2, x);

    m5_reset_stats(0, 0);
    for (int it = 0; it < ITERS; it++) {
        for (int s = 0; s < BATCH; s++) {
            preds[s] = forward(x[s], logits[s]);
            checksum = checksum * 31u + (uint32_t)preds[s];
        }
    }
    m5_dump_stats(0, 0);

    print_header("fp32");
    for (int s = 0; s < BATCH; s++) {
        print_sample(s, preds[s], logits[s]);
    }
    print_footer(checksum);
    return 0;
}
