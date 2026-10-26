# Programming Techniques — Recursion

## 1. What recursion is

Recursion is a programming technique where a function calls itself to solve a problem. This approach breaks a complex problem into smaller, more manageable subproblems. A recursive function typically consists of two parts: a base case and a recursive case. Recursion is particularly useful for problems that can be naturally divided into similar subproblems, such as tree traversals, sorting algorithms, and mathematical computations. However, it requires careful design to avoid infinite loops and excessive memory usage. Recursion simplifies code by reducing the need for explicit loops and auxiliary data structures.

## 2. Base case and recursive case

A base case is the simplest instance of a problem that can be solved without further recursion. It acts as a stopping condition to prevent infinite recursion. For example, in a factorial function, the base case is when the input is 0 or 1, returning 1. A recursive case is when the function calls itself with a modified argument, gradually reducing the problem size. The recursive case must eventually reach the base case to ensure termination. Without a properly defined base case, a recursive function may result in a stack overflow due to excessive function calls.

## 3. The call stack

The call stack is a data structure used by programming languages to keep track of function calls. Each time a function is called, a new frame is added to the stack, storing information such as the function's parameters and return address. In recursion, multiple function calls are added to the stack until the base case is reached. Once the base case is processed, the stack begins to unwind, and each function call returns its result to the previous frame. If the recursion depth becomes too large, the call stack may exceed its capacity, leading to a stack overflow error. This can occur when the base case is not properly defined or when the recursion depth is unbounded.

## 4. Example: factorial

The factorial of a number $ n $ is the product of all positive integers up to $ n $. A recursive implementation of the factorial function can be defined as follows:

```plaintext
function factorial(n):
    if n == 0:
        return 1
    else:
        return n * factorial(n - 1)
```

This function calculates the factorial by repeatedly reducing $ n $ by 1 until it reaches the base case of $ n = 0 $. The recursive approach simplifies the code but may be less efficient than an iterative implementation due to the overhead of multiple function calls. However, it clearly expresses the mathematical definition of the factorial function.

## 5. Example: binary search

Binary search is an efficient algorithm for finding an item in a sorted list. A recursive implementation of binary search works by repeatedly dividing the search interval in half. The algorithm compares the target value to the middle element of the array and narrows the search to the left or right half, depending on the comparison. The base case occurs when the target is found or the search interval is empty. A recursive implementation of binary search can be written as:

```plaintext
function binary_search(arr, target, low, high):
    if low > high:
        return -1
    mid = (low + high) // 2
    if arr[mid] == target:
        return mid
    elif arr[mid] < target:
        return binary_search(arr, target, mid + 1, high)
    else:
        return binary_search(arr, target, low, mid - 1)
```

This recursive approach effectively reduces the problem size with each call, ensuring a logarithmic time complexity. However, it requires careful handling of the indices to avoid infinite recursion.

## 6. Recursion versus iteration

Recursion and iteration are both techniques for solving problems that involve repetition. Recursion uses function calls to repeat a process, while iteration uses loops. In terms of time complexity, both approaches can be equally efficient, but recursion may introduce additional overhead due to function call overhead. In terms of memory usage, recursion typically consumes more memory than iteration because each recursive call adds a new frame to the call stack. Iteration is generally more memory-efficient and may be preferred for problems with large input sizes or deep recursion depths. However, recursion can lead to more readable and concise code for certain types of problems.

## 7. Memoization

Memoization is a technique used to optimize recursive functions by storing the results of expensive function calls and reusing them when the same inputs occur again. This can significantly reduce the number of recursive calls and improve performance. Memoization is particularly useful for problems with overlapping subproblems, such as the Fibonacci sequence or dynamic programming problems. A memoized function typically uses a cache or dictionary to store previously computed results. While memoization can improve performance, it increases memory usage and may not be suitable for all types of problems.

## 8. Summary

- Recursion is a technique where a function calls itself to solve a problem.
- A base case is the simplest instance of a problem that stops the recursion.
- The call stack keeps track of function calls and can lead to stack overflow if not managed properly.
- Recursion is useful for problems that can be divided into smaller subproblems, such as factorial and binary search.
- Recursion may be less efficient than iteration in terms of memory and time complexity.
