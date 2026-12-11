package com.example.math;

/**
 * Matrice de doubles avec opérations de base (boucles imbriquées).
 */
public class Matrix {

    private final int rows;
    private final int cols;
    private final double[][] data;

    public Matrix(int rows, int cols) {
        if (rows <= 0 || cols <= 0) {
            throw new IllegalArgumentException("Dimensions invalides");
        }
        this.rows = rows;
        this.cols = cols;
        this.data = new double[rows][cols];
    }

    public Matrix(double[][] values) {
        this(values.length, values[0].length);
        for (int i = 0; i < rows; i++) {
            for (int j = 0; j < cols; j++) {
                data[i][j] = values[i][j];
            }
        }
    }

    public static Matrix identity(int size) {
        Matrix m = new Matrix(size, size);
        for (int i = 0; i < size; i++) {
            m.data[i][i] = 1.0;
        }
        return m;
    }

    public int getRows() {
        return rows;
    }

    public int getCols() {
        return cols;
    }

    public double get(int i, int j) {
        return data[i][j];
    }

    public void set(int i, int j, double value) {
        data[i][j] = value;
    }

    public Matrix add(Matrix other) {
        checkSameSize(other);
        Matrix result = new Matrix(rows, cols);
        for (int i = 0; i < rows; i++) {
            for (int j = 0; j < cols; j++) {
                result.data[i][j] = this.data[i][j] + other.data[i][j];
            }
        }
        return result;
    }

    public Matrix multiply(Matrix other) {
        if (this.cols != other.rows) {
            throw new IllegalArgumentException("Dimensions incompatibles pour le produit");
        }
        Matrix result = new Matrix(this.rows, other.cols);
        for (int i = 0; i < this.rows; i++) {
            for (int j = 0; j < other.cols; j++) {
                double sum = 0.0;
                for (int k = 0; k < this.cols; k++) {
                    sum += this.data[i][k] * other.data[k][j];
                }
                result.data[i][j] = sum;
            }
        }
        return result;
    }

    public Matrix transpose() {
        Matrix result = new Matrix(cols, rows);
        for (int i = 0; i < rows; i++) {
            for (int j = 0; j < cols; j++) {
                result.data[j][i] = data[i][j];
            }
        }
        return result;
    }

    /** Déterminant par développement de Laplace (récursif). */
    public double determinant() {
        if (rows != cols) {
            throw new UnsupportedOperationException("Matrice non carrée");
        }
        if (rows == 1) {
            return data[0][0];
        }
        if (rows == 2) {
            return data[0][0] * data[1][1] - data[0][1] * data[1][0];
        }
        double det = 0.0;
        for (int col = 0; col < cols; col++) {
            double sign = (col % 2 == 0) ? 1.0 : -1.0;
            det += sign * data[0][col] * minor(0, col).determinant();
        }
        return det;
    }

    private Matrix minor(int excludedRow, int excludedCol) {
        Matrix result = new Matrix(rows - 1, cols - 1);
        int r = 0;
        for (int i = 0; i < rows; i++) {
            if (i == excludedRow) {
                continue;
            }
            int c = 0;
            for (int j = 0; j < cols; j++) {
                if (j == excludedCol) {
                    continue;
                }
                result.data[r][c] = data[i][j];
                c++;
            }
            r++;
        }
        return result;
    }

    public boolean isSymmetric() {
        if (rows != cols) {
            return false;
        }
        for (int i = 0; i < rows; i++) {
            for (int j = i + 1; j < cols; j++) {
                if (!MathUtils.almostEqual(data[i][j], data[j][i])) {
                    return false;
                }
            }
        }
        return true;
    }

    private void checkSameSize(Matrix other) {
        if (rows != other.rows || cols != other.cols) {
            throw new IllegalArgumentException("Tailles différentes");
        }
    }

    @Override
    public String toString() {
        StringBuilder sb = new StringBuilder();
        for (double[] row : data) {
            sb.append("[");
            for (int j = 0; j < row.length; j++) {
                sb.append(String.format("%6.2f", row[j]));
                if (j < row.length - 1) {
                    sb.append(", ");
                }
            }
            sb.append("]\n");
        }
        return sb.toString();
    }
}
