package com.example.geometry;

public class Rectangle extends AbstractShape {

    private final Point topLeft;
    private final double width;
    private final double height;

    public Rectangle(Point topLeft, double width, double height) {
        this("Rectangle", topLeft, width, height);
    }

    protected Rectangle(String name, Point topLeft, double width, double height) {
        super(name);
        if (width <= 0 || height <= 0) {
            throw new IllegalArgumentException("Dimensions invalides");
        }
        this.topLeft = topLeft;
        this.width = width;
        this.height = height;
    }

    public double getWidth() {
        return width;
    }

    public double getHeight() {
        return height;
    }

    @Override
    public double area() {
        return width * height;
    }

    @Override
    public double perimeter() {
        return 2 * (width + height);
    }

    public double diagonal() {
        return Math.sqrt(width * width + height * height);
    }

    public boolean contains(Point p) {
        boolean insideX = p.getX() >= topLeft.getX() && p.getX() <= topLeft.getX() + width;
        boolean insideY = p.getY() <= topLeft.getY() && p.getY() >= topLeft.getY() - height;
        return insideX && insideY;
    }

    public boolean isSquare() {
        return width == height;
    }
}
