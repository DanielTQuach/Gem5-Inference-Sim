#include <stdio.h>

/* 128 inputs, 64 hidden units, 10 classes.
 * Weights and biases are stored as FP32 and every element is read.
 * N_w = (128 * 64) + (64 * 10) = 8832 weights, 35328 bytes.
 * Each hidden unit matches two inputs, so ReLU(sum) is 2.
 * Class 3 sums every hidden unit, so the predicted class is 3.
 */

#define INPUTS 128
#define HIDDEN 64
#define CLASSES 10

static float input[INPUTS];
static float w1[HIDDEN][INPUTS];
static float b1[HIDDEN];
static float w2[CLASSES][HIDDEN];
static float b2[CLASSES];

static void init_network(void)
{
    for (int i = 0; i < INPUTS; i++) {
        input[i] = 1.0f;
    }

    for (int h = 0; h < HIDDEN; h++) {
        b1[h] = 0.0f;
        for (int i = 0; i < INPUTS; i++) {
            w1[h][i] = (i % HIDDEN == h) ? 1.0f : 0.0f;
        }
    }

    for (int c = 0; c < CLASSES; c++) {
        b2[c] = 0.0f;
        for (int h = 0; h < HIDDEN; h++) {
            w2[c][h] = (c == 3) ? 1.0f : 0.0f;
        }
    }
}

static float relu(float value)
{
    return value > 0.0f ? value : 0.0f;
}

int main(void)
{
    float hidden[HIDDEN];
    float logits[CLASSES];
    int predicted = 0;

    init_network();

    for (int h = 0; h < HIDDEN; h++) {
        float sum = b1[h];
        for (int i = 0; i < INPUTS; i++) {
            sum += input[i] * w1[h][i];
        }
        hidden[h] = relu(sum);
    }

    for (int c = 0; c < CLASSES; c++) {
        float sum = b2[c];
        for (int h = 0; h < HIDDEN; h++) {
            sum += hidden[h] * w2[c][h];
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
