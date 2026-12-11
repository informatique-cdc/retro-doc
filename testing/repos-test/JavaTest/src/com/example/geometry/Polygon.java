package com.example.geometry;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Polygone quelconque défini par une liste de sommets.
 */
public class Polygon extends AbstractShape {

    private final List<Point> vertices;

    public Polygon(List<Point> vertices) {
        super("Polygone");
        if (vertices.size() < 3) {
            throw new IllegalArgumentException("Un polygone a au moins 3 sommets");
        }
        this.vertices = new ArrayList<>(vertices);
    }

    public List<Point> getVertices() {
        return Collections.unmodifiableList(vertices);
    }

    /** Aire par la formule du lacet (shoelace). */
    @Override
    public double area() {
        double sum = 0;
        int n = vertices.size();
        for (int i = 0; i < n; i++) {
            Point current = vertices.get(i);
            Point next = vertices.get((i + 1) % n);
            sum += current.getX() * next.getY() - next.getX() * current.getY();
        }
        return Math.abs(sum) / 2.0;
    }

    @Override
    public double perimeter() {
        double total = 0;
        int n = vertices.size();
        for (int i = 0; i < n; i++) {
            total += vertices.get(i).distanceTo(vertices.get((i + 1) % n));
        }
        return total;
    }

    /** Vérifie si le polygone est convexe via le signe des produits vectoriels. */
    public boolean isConvex() {
        int n = vertices.size();
        int sign = 0;
        for (int i = 0; i < n; i++) {
            Point p0 = vertices.get(i);
            Point p1 = vertices.get((i + 1) % n);
            Point p2 = vertices.get((i + 2) % n);
            double cross = (p1.getX() - p0.getX()) * (p2.getY() - p1.getY())
                    - (p1.getY() - p0.getY()) * (p2.getX() - p1.getX());
            if (cross == 0) {
                continue;
            }
            int currentSign = cross > 0 ? 1 : -1;
            if (sign == 0) {
                sign = currentSign;
            } else if (sign != currentSign) {
                return false;
            }
        }
        return true;
    }

    /** Test d'appartenance par lancer de rayon (ray casting). */
    public boolean contains(Point p) {
        boolean inside = false;
        int n = vertices.size();
        for (int i = 0, j = n - 1; i < n; j = i++) {
            Point vi = vertices.get(i);
            Point vj = vertices.get(j);
            boolean crosses = (vi.getY() > p.getY()) != (vj.getY() > p.getY());
            if (crosses) {
                double xIntersect = (vj.getX() - vi.getX()) * (p.getY() - vi.getY())
                        / (vj.getY() - vi.getY()) + vi.getX();
                if (p.getX() < xIntersect) {
                    inside = !inside;
                }
            }
        }
        return inside;
    }
}
