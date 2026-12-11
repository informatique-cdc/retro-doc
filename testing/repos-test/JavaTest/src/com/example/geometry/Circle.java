package com.example.geometry;

public class Circle extends AbstractShape {

    private final Point center;
    private final double radius;

    public Circle(Point center, double radius) {
        super("Cercle");
        if (radius <= 0) {
            throw new IllegalArgumentException("Le rayon doit être strictement positif");
        }
        this.center = center;
        this.radius = radius;
    }

    public Circle(double radius) {
        this(Point.ORIGIN, radius);
    }

    public Point getCenter() {
        return center;
    }

    public double getRadius() {
        return radius;
    }

    @Override
    public double area() {
        return Math.PI * radius * radius;
    }

    @Override
    public double perimeter() {
        return 2 * Math.PI * radius;
    }

    public boolean contains(Point p) {
        return center.distanceTo(p) <= radius;
    }

    public boolean intersects(Circle other) {
        double distance = center.distanceTo(other.center);
        return distance <= this.radius + other.radius
                && distance >= Math.abs(this.radius - other.radius);
    }
}
