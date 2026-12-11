package com.example.geometry;

/**
 * Classe abstraite partagée par les formes : gère le nom et un compteur d'instances.
 */
public abstract class AbstractShape implements Shape {

    private static int instanceCount = 0;

    private final String name;

    protected AbstractShape(String name) {
        this.name = name;
        instanceCount++;
    }

    @Override
    public String getName() {
        return name;
    }

    public static int getInstanceCount() {
        return instanceCount;
    }

    /** Template method : utilise les méthodes abstraites des sous-classes. */
    public String describe() {
        return String.format("%s [aire=%.2f, périmètre=%.2f]", name, area(), perimeter());
    }

    @Override
    public String toString() {
        return describe();
    }
}
