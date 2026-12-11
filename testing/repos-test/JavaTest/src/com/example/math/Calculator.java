package com.example.math;

import java.util.ArrayDeque;
import java.util.Deque;

/**
 * Évaluateur d'expressions en notation polonaise inverse (RPN).
 * Exemple : "3 4 + 2 *" = 14
 */
public class Calculator {

    private int evaluationCount = 0;

    public double evaluateRpn(String expression) {
        Deque<Double> stack = new ArrayDeque<>();
        String[] tokens = expression.trim().split("\\s+");

        for (String token : tokens) {
            if (isNumber(token)) {
                stack.push(Double.parseDouble(token));
            } else {
                if (stack.size() < 2) {
                    throw new IllegalStateException("Expression invalide près de : " + token);
                }
                double right = stack.pop();
                double left = stack.pop();
                Operation op = Operation.fromSymbol(token);
                stack.push(op.apply(left, right));
            }
        }

        if (stack.size() != 1) {
            throw new IllegalStateException("Expression mal formée");
        }
        evaluationCount++;
        return stack.pop();
    }

    /** Version sûre : capture les erreurs et retourne une valeur par défaut. */
    public double safeEvaluate(String expression, double defaultValue) {
        double result = defaultValue;
        try {
            result = evaluateRpn(expression);
        } catch (ArithmeticException e) {
            System.out.println("Erreur arithmétique : " + e.getMessage());
        } catch (IllegalArgumentException | IllegalStateException e) {
            System.out.println("Expression invalide : " + e.getMessage());
        } finally {
            System.out.println("Évaluation terminée pour : " + expression);
        }
        return result;
    }

    public int getEvaluationCount() {
        return evaluationCount;
    }

    private static boolean isNumber(String token) {
        try {
            Double.parseDouble(token);
            return true;
        } catch (NumberFormatException e) {
            return false;
        }
    }
}
