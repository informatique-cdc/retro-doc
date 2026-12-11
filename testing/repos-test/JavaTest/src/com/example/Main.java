package com.example;

import com.example.geometry.AbstractShape;
import com.example.geometry.Circle;
import com.example.geometry.Point;
import com.example.geometry.Polygon;
import com.example.geometry.Rectangle;
import com.example.geometry.Shape;
import com.example.geometry.ShapeUtils;
import com.example.geometry.Square;
import com.example.geometry.Triangle;
import com.example.math.Calculator;
import com.example.math.Fraction;
import com.example.math.MathUtils;
import com.example.math.Matrix;
import com.example.math.Statistics;

import java.util.Arrays;
import java.util.List;

public class Main {

    public static void main(String[] args) {
        demoMath();
        demoFractions();
        demoMatrix();
        demoStatistics();
        demoCalculator();
        demoGeometry();
    }

    private static void demoMath() {
        System.out.println("=== MathUtils ===");
        System.out.println("10! = " + MathUtils.factorial(10));
        System.out.println("fib(20) = " + MathUtils.fibonacci(20));
        System.out.println("pgcd(84, 36) = " + MathUtils.gcd(84, 36));
        System.out.println("ppcm(4, 6) = " + MathUtils.lcm(4, 6));
        System.out.println("2^10 = " + MathUtils.power(2, 10));
        System.out.println("sqrt(2) ~ " + MathUtils.sqrtNewton(2));
        System.out.println("somme des premiers < 50 = " + MathUtils.sumOfPrimesBelow(50));

        StringBuilder primes = new StringBuilder();
        for (int i = 0; i < 30; i++) {
            if (MathUtils.isPrime(i)) {
                primes.append(i).append(' ');
            }
        }
        System.out.println("Premiers < 30 : " + primes.toString().trim());
    }

    private static void demoFractions() {
        System.out.println("\n=== Fractions ===");
        Fraction half = new Fraction(1, 2);
        Fraction third = new Fraction(1, 3);
        System.out.println(half + " + " + third + " = " + half.add(third));
        System.out.println(half + " - " + third + " = " + half.subtract(third));
        System.out.println(half + " * " + third + " = " + half.multiply(third));
        System.out.println(half + " / " + third + " = " + half.divide(third));

        Fraction sum = new Fraction(0);
        for (int i = 1; i <= 5; i++) {
            sum = sum.add(new Fraction(1, i));
        }
        System.out.println("Somme harmonique H5 = " + sum + " ~ " + sum.toDouble());
    }

    private static void demoMatrix() {
        System.out.println("\n=== Matrices ===");
        Matrix a = new Matrix(new double[][]{
                {2, 0, 1},
                {1, 3, 2},
                {1, 1, 1}
        });
        Matrix id = Matrix.identity(3);
        System.out.println("A =\n" + a);
        System.out.println("A * I =\n" + a.multiply(id));
        System.out.println("A^T =\n" + a.transpose());
        System.out.println("det(A) = " + a.determinant());
        System.out.println("A symétrique ? " + a.isSymmetric());
    }

    private static void demoStatistics() {
        System.out.println("\n=== Statistiques ===");
        Statistics stats = new Statistics(4, 8, 15, 16, 23, 42, 8);
        System.out.println("moyenne = " + stats.mean());
        System.out.println("médiane = " + stats.median());
        System.out.println("écart-type = " + stats.standardDeviation());
        System.out.println("min = " + stats.min() + ", max = " + stats.max());
        System.out.println("modes = " + stats.modes());
    }

    private static void demoCalculator() {
        System.out.println("\n=== Calculatrice RPN ===");
        Calculator calc = new Calculator();
        String[] expressions = {"3 4 + 2 *", "5 1 2 + 4 * + 3 -", "2 3 ^", "1 0 /", "1 +"};
        for (String expr : expressions) {
            double result = calc.safeEvaluate(expr, Double.NaN);
            System.out.println(expr + " => " + result);
        }
        System.out.println("Évaluations réussies : " + calc.getEvaluationCount());
    }

    private static void demoGeometry() {
        System.out.println("\n=== Géométrie ===");
        Circle circle = new Circle(new Point(0, 0), 2);
        Rectangle rect = new Rectangle(new Point(0, 4), 5, 4);
        Square square = new Square(new Point(1, 1), 3);
        Triangle triangle = new Triangle(new Point(0, 0), new Point(3, 0), new Point(0, 4));
        Polygon hexagon = buildRegularPolygon(6, 1.5);

        List<Shape> shapes = Arrays.asList(circle, rect, square, triangle, hexagon);
        for (Shape s : shapes) {
            System.out.println(s);
        }

        System.out.println("Aire totale = " + ShapeUtils.totalArea(shapes));
        System.out.println("Plus grande forme = " + ShapeUtils.largest(shapes).getName());
        System.out.println("Formes d'aire > 10 : " + ShapeUtils.namesOfShapesBiggerThan(shapes, 10));
        System.out.println("Comptage par type : " + Arrays.toString(ShapeUtils.countByType(shapes)));
        System.out.println("Triangle : " + triangle.classify() + ", rectangle ? " + triangle.isRightTriangle());
        System.out.println("Hexagone convexe ? " + hexagon.isConvex());
        System.out.println("Origine dans l'hexagone ? " + hexagon.contains(Point.ORIGIN));
        System.out.println("Instances de formes créées : " + AbstractShape.getInstanceCount());
    }

    private static Polygon buildRegularPolygon(int sides, double radius) {
        Point[] points = new Point[sides];
        double step = 2 * Math.PI / sides;
        for (int i = 0; i < sides; i++) {
            points[i] = new Point(radius, 0).rotate(i * step);
        }
        return new Polygon(Arrays.asList(points));
    }
}
