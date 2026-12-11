package com.example.geometry;

public class Triangle extends AbstractShape {

    public enum Kind {
        EQUILATERAL, ISOSCELES, SCALENE
    }

    private final Point a;
    private final Point b;
    private final Point c;

    public Triangle(Point a, Point b, Point c) {
        super("Triangle");
        if (isDegenerate(a, b, c)) {
            throw new IllegalArgumentException("Les trois points sont alignés");
        }
        this.a = a;
        this.b = b;
        this.c = c;
    }

    private static boolean isDegenerate(Point a, Point b, Point c) {
        double cross = (b.getX() - a.getX()) * (c.getY() - a.getY())
                - (b.getY() - a.getY()) * (c.getX() - a.getX());
        return Math.abs(cross) < 1e-9;
    }

    @Override
    public double area() {
        // Formule de Héron
        double s = perimeter() / 2;
        double ab = a.distanceTo(b);
        double bc = b.distanceTo(c);
        double ca = c.distanceTo(a);
        return Math.sqrt(s * (s - ab) * (s - bc) * (s - ca));
    }

    @Override
    public double perimeter() {
        return a.distanceTo(b) + b.distanceTo(c) + c.distanceTo(a);
    }

    public Kind classify() {
        double ab = a.distanceTo(b);
        double bc = b.distanceTo(c);
        double ca = c.distanceTo(a);
        boolean abEqBc = Math.abs(ab - bc) < 1e-9;
        boolean bcEqCa = Math.abs(bc - ca) < 1e-9;
        boolean caEqAb = Math.abs(ca - ab) < 1e-9;

        if (abEqBc && bcEqCa) {
            return Kind.EQUILATERAL;
        } else if (abEqBc || bcEqCa || caEqAb) {
            return Kind.ISOSCELES;
        } else {
            return Kind.SCALENE;
        }
    }

    /** Vérifie si le triangle est rectangle (théorème de Pythagore). */
    public boolean isRightTriangle() {
        double[] sides = {a.distanceTo(b), b.distanceTo(c), c.distanceTo(a)};
        // trouve l'indice du plus grand côté
        int maxIndex = 0;
        for (int i = 1; i < sides.length; i++) {
            if (sides[i] > sides[maxIndex]) {
                maxIndex = i;
            }
        }
        double hyp = sides[maxIndex];
        double sumSquares = 0;
        for (int i = 0; i < sides.length; i++) {
            if (i != maxIndex) {
                sumSquares += sides[i] * sides[i];
            }
        }
        return Math.abs(hyp * hyp - sumSquares) < 1e-6;
    }

    public Point centroid() {
        return new Point((a.getX() + b.getX() + c.getX()) / 3,
                (a.getY() + b.getY() + c.getY()) / 3);
    }
}
