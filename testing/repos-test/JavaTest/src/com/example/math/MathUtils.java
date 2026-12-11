package com.example.math;

/**
 * Fonctions mathématiques utilitaires (méthodes statiques).
 */
public final class MathUtils {

    public static final double EPSILON = 1e-9;

    private MathUtils() {
        // classe utilitaire : pas d'instanciation
    }

    /** Factorielle récursive. */
    public static long factorial(int n) {
        if (n < 0) {
            throw new IllegalArgumentException("n doit être positif : " + n);
        }
        if (n <= 1) {
            return 1;
        }
        return n * factorial(n - 1);
    }

    /** Suite de Fibonacci itérative. */
    public static long fibonacci(int n) {
        if (n <= 0) {
            return 0;
        }
        long previous = 0;
        long current = 1;
        for (int i = 2; i <= n; i++) {
            long next = previous + current;
            previous = current;
            current = next;
        }
        return current;
    }

    /** PGCD par l'algorithme d'Euclide (boucle while). */
    public static int gcd(int a, int b) {
        a = Math.abs(a);
        b = Math.abs(b);
        while (b != 0) {
            int temp = b;
            b = a % b;
            a = temp;
        }
        return a;
    }

    /** PPCM calculé à partir du PGCD. */
    public static int lcm(int a, int b) {
        if (a == 0 || b == 0) {
            return 0;
        }
        return Math.abs(a / gcd(a, b) * b);
    }

    /** Test de primalité avec sortie anticipée. */
    public static boolean isPrime(int n) {
        if (n < 2) {
            return false;
        }
        if (n == 2) {
            return true;
        }
        if (n % 2 == 0) {
            return false;
        }
        for (int i = 3; i * i <= n; i += 2) {
            if (n % i == 0) {
                return false;
            }
        }
        return true;
    }

    /** Exponentiation rapide. */
    public static long power(long base, int exponent) {
        if (exponent < 0) {
            throw new IllegalArgumentException("exposant négatif");
        }
        long result = 1;
        long b = base;
        int e = exponent;
        while (e > 0) {
            if ((e & 1) == 1) {
                result *= b;
            }
            b *= b;
            e >>= 1;
        }
        return result;
    }

    /** Racine carrée par la méthode de Newton (boucle do-while). */
    public static double sqrtNewton(double value) {
        if (value < 0) {
            return Double.NaN;
        }
        if (value == 0) {
            return 0;
        }
        double x = value;
        double previous;
        int iterations = 0;
        do {
            previous = x;
            x = 0.5 * (x + value / x);
            iterations++;
        } while (Math.abs(x - previous) > EPSILON && iterations < 100);
        return x;
    }

    /** Somme des nombres premiers inférieurs à une borne (utilise continue). */
    public static int sumOfPrimesBelow(int limit) {
        int sum = 0;
        for (int i = 0; i < limit; i++) {
            if (!isPrime(i)) {
                continue;
            }
            sum += i;
        }
        return sum;
    }

    /** Clamp avec opérateur ternaire. */
    public static double clamp(double value, double min, double max) {
        return value < min ? min : (value > max ? max : value);
    }

    public static boolean almostEqual(double a, double b) {
        return Math.abs(a - b) < EPSILON;
    }
}
