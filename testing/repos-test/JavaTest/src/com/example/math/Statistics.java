package com.example.math;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Statistiques descriptives sur un tableau de valeurs.
 */
public class Statistics {

    private final double[] values;

    public Statistics(double... values) {
        if (values == null || values.length == 0) {
            throw new IllegalArgumentException("Aucune valeur fournie");
        }
        this.values = Arrays.copyOf(values, values.length);
    }

    public double mean() {
        double sum = 0;
        for (double v : values) {
            sum += v;
        }
        return sum / values.length;
    }

    public double median() {
        double[] sorted = Arrays.copyOf(values, values.length);
        bubbleSort(sorted);
        int middle = sorted.length / 2;
        if (sorted.length % 2 == 0) {
            return (sorted[middle - 1] + sorted[middle]) / 2.0;
        } else {
            return sorted[middle];
        }
    }

    public double variance() {
        double m = mean();
        double acc = 0;
        for (double v : values) {
            double diff = v - m;
            acc += diff * diff;
        }
        return acc / values.length;
    }

    public double standardDeviation() {
        return MathUtils.sqrtNewton(variance());
    }

    public double min() {
        double result = values[0];
        for (int i = 1; i < values.length; i++) {
            if (values[i] < result) {
                result = values[i];
            }
        }
        return result;
    }

    public double max() {
        double result = values[0];
        int i = 1;
        while (i < values.length) {
            if (values[i] > result) {
                result = values[i];
            }
            i++;
        }
        return result;
    }

    /** Retourne la ou les valeurs les plus fréquentes. */
    public List<Double> modes() {
        Map<Double, Integer> counts = new HashMap<>();
        int bestCount = 0;
        for (double v : values) {
            int c = counts.getOrDefault(v, 0) + 1;
            counts.put(v, c);
            if (c > bestCount) {
                bestCount = c;
            }
        }
        List<Double> result = new ArrayList<>();
        for (Map.Entry<Double, Integer> entry : counts.entrySet()) {
            if (entry.getValue() == bestCount) {
                result.add(entry.getKey());
            }
        }
        return result;
    }

    /** Tri à bulles volontairement simple (boucles imbriquées + drapeau + break). */
    private static void bubbleSort(double[] array) {
        int n = array.length;
        for (int i = 0; i < n - 1; i++) {
            boolean swapped = false;
            for (int j = 0; j < n - 1 - i; j++) {
                if (array[j] > array[j + 1]) {
                    double tmp = array[j];
                    array[j] = array[j + 1];
                    array[j + 1] = tmp;
                    swapped = true;
                }
            }
            if (!swapped) {
                break;
            }
        }
    }
}
