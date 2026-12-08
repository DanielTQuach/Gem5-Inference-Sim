#include <stdint.h>
#include <stdio.h>

/* INT8 version of tiny_mlp.c: 128 inputs, 64 hidden units, 10 classes.
 * Inputs and weights are int8, biases are int32, and every dot product
 * accumulates in int32. Every element is read.
 * N_w = (128 * 64) + (64 * 10) = 8832 weights, 8832 bytes.
 * Each hidden unit matches two inputs, so ReLU(sum) is 2.
 * Hidden activations are requantized to int8 with a clamp to [0, 127].
 * Class 3 sums every hidden unit, so the predicted class is 3.
 */

#define INPUTS 128
#define HIDDEN 64
#define CLASSES 10

static int8_t input[INPUTS];
static int8_t w1[HIDDEN][INPUTS];
static int32_t b1[HIDDEN];
static int8_t w2[CLASSES][HIDDEN];
static int32_t b2[CLASSES];

static void init_network(void)
{
    for (int i = 0; i < INPUTS; i++) {
        input[i] = 1;
    }

    for (int h = 0; h < HIDDEN; h++) {
        b1[h] = 0;
        for (int i = 0; i < INPUTS; i++) {
            w1[h][i] = (i % HIDDEN == h) ? 1 : 0;
        }
    }

    for (int c = 0; c < CLASSES; c++) {
        b2[c] = 0;
        for (int h = 0; h < HIDDEN; h++) {
            w2[c][h] = (c == 3) ? 1 : 0;
        }
    }
}

static int8_t relu_requantize(int32_t value)
{
    if (value < 0) {
        return 0;
    }
    return value > 127 ? 127 : (int8_t)value;
}

int main(void)
{
    int8_t hidden[HIDDEN];
    int32_t logits[CLASSES];
    int predicted = 0;

    init_network();

    for (int h = 0; h < HIDDEN; h++) {
        int32_t sum = b1[h];
        for (int i = 0; i < INPUTS; i++) {
            sum += (int32_t)input[i] * w1[h][i];
        }
        hidden[h] = relu_requantize(sum);
    }

    for (int c = 0; c < CLASSES; c++) {
        int32_t sum = b2[c];
        for (int h = 0; h < HIDDEN; h++) {
            sum += (int32_t)hidden[h] * w2[c][h];
        }
        logits[c] = sum;
        if (logits[c] > logits[predicted]) {
            predicted = c;
        }
    }

    printf("%d %d %d\n", INPUTS, HIDDEN, CLASSES);
    printf("class %d\n", predicted);
    return predicted == 3 ? 0 : 1;
}
