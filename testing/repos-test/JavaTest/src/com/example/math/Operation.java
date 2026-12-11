package com.example.math;

/**
 * Énumération d'opérations arithmétiques (switch sur enum).
 */
public enum Operation {
    ADD("+"),
    SUBTRACT("-"),
    MULTIPLY("*"),
    DIVIDE("/"),
    MODULO("%"),
    POWER("^");

    private final String symbol;

    Operation(String symbol) {
        this.symbol = symbol;
    }

    public String getSymbol() {
        return symbol;
    }

    public double apply(double a, double b) {
        double result;
        switch (this) {
            case ADD:
                result = a + b;
                break;
            case SUBTRACT:
                result = a - b;
                break;
            case MULTIPLY:
                result = a * b;
                break;
            case DIVIDE:
                if (b == 0) {
                    throw new ArithmeticException("Division par zéro");
                }
                result = a / b;
                break;
            case MODULO:
                result = a % b;
                break;
            case POWER:
                result = Math.pow(a, b);
                break;
            default:
                throw new IllegalStateException("Opération inconnue : " + this);
        }
        return result;
    }

    public static Operation fromSymbol(String symbol) {
        for (Operation op : values()) {
            if (op.symbol.equals(symbol)) {
                return op;
            }
        }
        throw new IllegalArgumentException("Symbole inconnu : " + symbol);
    }
}
