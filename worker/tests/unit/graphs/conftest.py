"""Unit test configuration for graphs.

This module provides a Java source exercising most constructs the Java graph
services handle, shared by several graphs test modules.
"""

from typing import Any

import pytest

from app.graphs.service.preparer import JavaSourcePreparerService

_JAVA_SOURCE = """\
package com.example.shop;

import java.util.List;
import java.util.ArrayList;
import java.io.*;
import static java.lang.Math.max;

/** A shopping cart. */
@Deprecated
public class Cart<T> extends BaseCart implements Iterable<T>, Comparable<Cart<T>> {

    private static final int LIMIT = 10;
    private final List<String> items = new ArrayList<>();
    private int total, count;
    protected Owner owner;

    public Cart(Owner owner) {
        this.owner = owner;
        super.init();
    }

    @Override
    public int compareTo(Cart<T> other) throws IllegalStateException, IOException {
        int diff = this.total - other.total;
        if (diff > 0) {
            return 1;
        } else if (diff < 0) {
            return -1;
        } else {
            return 0;
        }
    }

    public synchronized void add(String item, int price) {
        if (item == null) throw new IllegalArgumentException("null item");
        items.add(item);
        total += price;
        count++;
        this.count = count + 1;
        owner.notify(item);
    }

    public int sum(int[] prices) {
        int acc = 0;
        for (int i = 0; i < prices.length; i++) {
            if (prices[i] < 0) {
                continue;
            }
            acc = acc + prices[i];
        }
        for (int p : prices) {
            acc += p;
        }
        int j = 0;
        while (j < LIMIT) {
            j++;
            if (j == 5) {
                break;
            }
        }
        do {
            j--;
        } while (j > 0);
        return max(acc, j);
    }

    public String describe(int code) {
        String label;
        switch (code) {
            case 1:
                label = "one";
                break;
            case 2:
            case 3:
                label = "few";
                break;
            default:
                label = "many";
        }
        return label + ":" + items.size();
    }

    public void load(String path) {
        try (Reader r = new FileReader(path)) {
            int c = r.read();
            total = c;
        } catch (IOException | RuntimeException e) {
            System.out.println(e.getMessage());
        } finally {
            count = 0;
        }
        Runnable task = () -> System.out.println(path);
        task.run();
        assert total >= 0 : "negative";
        synchronized (this) {
            count = items.isEmpty() ? 0 : items.size();
        }
        Object o = (Object) owner;
        boolean isOwner = o instanceof Owner;
        String[] names = new String[] {"a", "b"};
        names[0] = owner.getName().trim();
        label:
        for (String n : names) {
            if (n.isEmpty()) continue label;
        }
    }

    public java.util.Iterator<T> iterator() {
        return null;
    }

    static class Line {
        double price;

        Line(double price) {
            this.price = price;
        }
    }
}

interface Priced {
    double price();

    default double discounted(double rate) {
        double p = price();
        return p * (1 - rate);
    }
}

enum Status implements Priced {
    OPEN("o"), CLOSED("c");

    private final String code;

    Status(String code) {
        this.code = code;
    }

    public double price() {
        return 0.0;
    }
}
"""


@pytest.fixture
def file_path() -> str:
    """A fixed relative path of the Java source."""
    return "src/com/example/shop/Cart.java"


@pytest.fixture
def java_source() -> str:
    """A Java source exercising most constructs the graph services handle."""
    return _JAVA_SOURCE


@pytest.fixture
def prepared_tree(java_source: str, file_path: str) -> Any:
    """The `javalang` tree of `java_source`, as the preparer shares it."""
    return JavaSourcePreparerService().prepare(java_source, file_path)
