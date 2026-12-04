#include <stdio.h>

/* 8 inputs, 8 hidden units, 4 classes.
 * W1 is the identity, so the hidden layer is ReLU(x).
 * Class 1 scores the first four hidden units, so this input predicts class 1.
 */

#define INPUTS 8
#define HIDDEN 8
#define CLASSES 4

static const float input[INPUTS] = {1, 1, 1, 1, 0, 0, 0, 0};

static const float w1[HIDDEN][INPUTS] = {
    {1, 0, 0, 0, 0, 0, 0, 0},
    {0, 1, 0, 0, 0, 0, 0, 0},
    {0, 0, 1, 0, 0, 0, 0, 0},
    {0, 0, 0, 1, 0, 0, 0, 0},
    {0, 0, 0, 0, 1, 0, 0, 0},
    {0, 0, 0, 0, 0, 1, 0, 0},
    {0, 0, 0, 0, 0, 0, 1, 0},
    {0, 0, 0, 0, 0, 0, 0, 1},
};

static const float b1[HIDDEN] = {0, 0, 0, 0, 0, 0, 0, 0};

static const float w2[CLASSES][HIDDEN] = {
    {0, 0, 0, 0, 0, 0, 0, 0},
    {1, 1, 1, 1, 0, 0, 0, 0},
    {0, 0, 0, 0, 0, 0, 0, 0},
    {0, 0, 0, 0, 0, 0, 0, 0},
};

static const float b2[CLASSES] = {0, 0, 0, 0};

static float relu(float value)
{
    return value > 0.0f ? value : 0.0f;
}

int main(void)
{
    float hidden[HIDDEN];
    float logits[CLASSES];
    int predicted = 0;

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

    printf("class %d\n", predicted);
    return 0;
}
