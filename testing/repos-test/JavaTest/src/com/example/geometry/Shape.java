package com.example.geometry;

/**
 * Interface commune à toutes les formes géométriques.
 */
public interface Shape {

    double area();

    double perimeter();

    String getName();

    /** Méthode par défaut : compare les aires de deux formes. */
    default boolean isLargerThan(Shape other) {
        return this.area() > other.area();
    }
}
