package com.example.geometry;

/**
 * Carré : héritage à deux niveaux (Square -> Rectangle -> AbstractShape).
 */
public class Square extends Rectangle {

    public Square(Point topLeft, double side) {
        super("Carré", topLeft, side, side);
    }

    public double getSide() {
        return getWidth();
    }

    public Circle inscribedCircle(Point center) {
        return new Circle(center, getSide() / 2);
    }
}
