/* INT8 version of mlp_fp32.c with the same model, inputs, batch, and ITERS.
 * Post-training static quantization, done during setup:
 *   - w1, w2, and the inputs use symmetric per-tensor scales, max|x| / 127.
 *   - Biases are int32 at the scale of the accumulator they are added to.
 *   - The hidden scale is calibrated from FP32 hidden activations over the
 *     batch. Requantization uses a fixed-point multiplier, so the measured
 *     loop has no floating-point work.
 * Weights: (128 * 64) + (64 * 10) = 8832 int8 values, 8832 bytes.
 */

#include "mlp_common.h"

#define REQ_SHIFT 24

static float w1f[HIDDEN][INPUTS];
static float b1f[HIDDEN];
static float w2f[CLASSES][HIDDEN];
static float b2f[CLASSES];
static float xf[BATCH][INPUTS];

static int8_t w1[HIDDEN][INPUTS];
static int32_t b1[HIDDEN];
static int8_t w2[CLASSES][HIDDEN];
static int32_t b2[CLASSES];
static int8_t x[BATCH][INPUTS];
static int32_t req_mult;
static float logit_scale;

static int32_t acc_out[BATCH][CLASSES];
static int preds[BATCH];

static float max_abs(const float *v, int n)
{
    float m = 0.0f;
    for (int i = 0; i < n; i++) {
        float a = v[i] < 0.0f ? -v[i] : v[i];
        if (a > m) {
            m = a;
        }
    }
    return m;
}

static int32_t round_to_int(float v)
{
    return (int32_t)(v >= 0.0f ? v + 0.5f : v - 0.5f);
}

static void quantize(const float *in, int8_t *out, int n, float scale)
{
    for (int i = 0; i < n; i++) {
        int32_t q = round_to_int(in[i] / scale);
        out[i] = (int8_t)(q > 127 ? 127 : (q < -127 ? -127 : q));
    }
}

static void quantize_model(void)
{
    float s_w1 = max_abs(&w1f[0][0], HIDDEN * INPUTS) / 127.0f;
    float s_w2 = max_abs(&w2f[0][0], CLASSES * HIDDEN) / 127.0f;
    float s_in = max_abs(&xf[0][0], BATCH * INPUTS) / 127.0f;

    /* Calibrate the hidden scale on the FP32 activations. */
    float h_max = 0.0f;
    for (int s = 0; s < BATCH; s++) {
        for (int h = 0; h < HIDDEN; h++) {
            float sum = b1f[h];
            for (int i = 0; i < INPUTS; i++) {
                sum += xf[s][i] * w1f[h][i];
            }
            if (sum > h_max) {
                h_max = sum;
            }
        }
    }
    float s_h = h_max / 127.0f;

    quantize(&w1f[0][0], &w1[0][0], HIDDEN * INPUTS, s_w1);
    quantize(&w2f[0][0], &w2[0][0], CLASSES * HIDDEN, s_w2);
    quantize(&xf[0][0], &x[0][0], BATCH * INPUTS, s_in);
    for (int h = 0; h < HIDDEN; h++) {
        b1[h] = round_to_int(b1f[h] / (s_in * s_w1));
    }
    for (int c = 0; c < CLASSES; c++) {
        b2[c] = round_to_int(b2f[c] / (s_h * s_w2));
    }

    req_mult = round_to_int(s_in * s_w1 / s_h * (float)(1 << REQ_SHIFT));
    logit_scale = s_h * s_w2;
}

static __attribute__((noinline)) int forward(const int8_t in[INPUTS],
                                             int32_t out[CLASSES])
{
    int8_t hidden[HIDDEN];
    int pred = 0;

    for (int h = 0; h < HIDDEN; h++) {
        int32_t acc = b1[h];
        for (int i = 0; i < INPUTS; i++) {
            acc += (int32_t)in[i] * w1[h][i];
        }
        if (acc < 0) {
            acc = 0;
        }
        int64_t q = ((int64_t)acc * req_mult + (1 << (REQ_SHIFT - 1))) >> REQ_SHIFT;
        hidden[h] = (int8_t)(q > 127 ? 127 : q);
    }

    for (int c = 0; c < CLASSES; c++) {
        int32_t acc = b2[c];
        for (int h = 0; h < HIDDEN; h++) {
            acc += (int32_t)hidden[h] * w2[c][h];
        }
        out[c] = acc;
        if (out[c] > out[pred]) {
            pred = c;
        }
    }
    return pred;
}

int main(void)
{
    uint32_t checksum = 0;

    generate_fp32_model(w1f, b1f, w2f, b2f, xf);
    quantize_model();

    m5_reset_stats(0, 0);
    for (int it = 0; it < ITERS; it++) {
        for (int s = 0; s < BATCH; s++) {
            preds[s] = forward(x[s], acc_out[s]);
            checksum = checksum * 31u + (uint32_t)preds[s];
        }
    }
    m5_dump_stats(0, 0);

    print_header("int8");
    for (int s = 0; s < BATCH; s++) {
        float logits[CLASSES];
        for (int c = 0; c < CLASSES; c++) {
            logits[c] = (float)acc_out[s][c] * logit_scale;
        }
        print_sample(s, preds[s], logits);
    }
    print_footer(checksum);
    return 0;
}
