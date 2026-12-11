package com.example.geometry;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.stream.Collectors;

/**
 * Opérations sur des collections de formes (polymorphisme, lambdas, streams).
 */
public final class ShapeUtils {

    private ShapeUtils() {
    }

    public static double totalArea(List<? extends Shape> shapes) {
        double total = 0;
        for (Shape s : shapes) {
            total += s.area();
        }
        return total;
    }

    public static Shape largest(List<? extends Shape> shapes) {
        if (shapes.isEmpty()) {
            return null;
        }
        Shape best = shapes.get(0);
        for (Shape s : shapes) {
            if (s.isLargerThan(best)) {
                best = s;
            }
        }
        return best;
    }

    public static List<Shape> sortByArea(List<? extends Shape> shapes) {
        List<Shape> copy = new ArrayList<>(shapes);
        copy.sort(Comparator.comparingDouble(Shape::area));
        return copy;
    }

    public static List<String> namesOfShapesBiggerThan(List<? extends Shape> shapes, double minArea) {
        return shapes.stream()
                .filter(s -> s.area() > minArea)
                .map(Shape::getName)
                .collect(Collectors.toList());
    }

    /** Compte les formes par type avec instanceof (ordre important : Square avant Rectangle). */
    public static int[] countByType(List<? extends Shape> shapes) {
        int circles = 0;
        int squares = 0;
        int rectangles = 0;
        int others = 0;
        for (Shape s : shapes) {
            if (s instanceof Circle) {
                circles++;
            } else if (s instanceof Square) {
                squares++;
            } else if (s instanceof Rectangle) {
                rectangles++;
            } else {
                others++;
            }
        }
        return new int[]{circles, squares, rectangles, others};
    }
}
