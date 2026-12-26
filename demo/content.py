# ruff: noqa: E501 - lesson text reads better on one line
"""The made-up study material of the demo account, written by hand for the demo (no AI call)."""

COURSES = [
    {"code": "CT101", "name": "Computational Thinking", "credits": 4, "color": "#E86F24"},
    {"code": "DS201", "name": "Data Structures", "credits": 3, "color": "#3F7D58"},
]

# Each Book: cards in reading order, then arrows (from, to, label) by card title.
BOOKS = [
    {
        "course": "CT101",
        "name": "Divide and Conquer",
        "description": "Breaking a problem into smaller ones, with binary search and merge sort.",
        "due_days": 12,
        "cards": [
            {
                "title": "Decomposition",
                "content": {
                    "format": "text",
                    "markdown": "## Decomposition\n\nDecomposition means **splitting a problem into "
                    "smaller parts** that can be solved one at a time. A good part is small, has a "
                    "clear input and output, and can be tested alone.\n\n**Divide and conquer** is "
                    "decomposition with a pattern:\n\n1. *Divide* the input into smaller inputs.\n"
                    "2. *Conquer* each one, usually by recursion.\n3. *Combine* the answers.\n\n"
                    "It works when the parts do not depend on each other. If they do, the same part "
                    "is solved many times, and dynamic programming is a better choice.",
                },
            },
            {
                "title": "Binary search",
                "content": {
                    "format": "text",
                    "markdown": "## Binary search\n\nBinary search finds a value in a **sorted** "
                    "list. It compares the value with the middle item and throws away the half that "
                    "cannot contain it.\n\n```python\ndef find(items, x):\n    low, high = 0, "
                    "len(items) - 1\n    while low <= high:\n        mid = (low + high) // 2\n"
                    "        if items[mid] == x:\n            return mid\n        if items[mid] < x:"
                    "\n            low = mid + 1\n        else:\n            high = mid - 1\n"
                    "    return -1\n```\n\nEvery step halves the list, so $n$ items need at most "
                    "$\\lfloor \\log_2 n \\rfloor + 1$ comparisons: 1,000 items need 10. On an "
                    "unsorted list the answer can be wrong.",
                },
            },
            {
                "title": "Merge sort",
                "content": {
                    "format": "text",
                    "markdown": "## Merge sort\n\nMerge sort splits a list into two halves, sorts "
                    "each half, and **merges** the two sorted halves. A list of one item is already "
                    "sorted: this is the base case.\n\nThe list is halved $\\log_2 n$ times and each "
                    "level merges $n$ items, so the time is\n\n$$T(n) = 2T(n/2) + n = O(n \\log n)$$"
                    "\n\nIt keeps equal items in their old order (it is *stable*), but it needs "
                    "extra memory for $n$ items.",
                },
            },
            {
                "title": "Key terms",
                "content": {
                    "format": "flashcard",
                    "cards": [
                        {
                            "front": "Decomposition",
                            "back": "Splitting a problem into smaller parts",
                        },
                        {
                            "front": "Base case",
                            "back": "The input solved directly, without recursion",
                        },
                        {"front": "Stable sort", "back": "Keeps equal items in their old order"},
                        {"front": "O(log n)", "back": "Time that grows by one step when n doubles"},
                        {
                            "front": "Recursion",
                            "back": "A function that calls itself on less input",
                        },
                    ],
                },
            },
            {
                "title": "Binary or linear search?",
                "content": {
                    "format": "comparison",
                    "reference_panel": 0,
                    "panels": [
                        {
                            "title": "Binary search",
                            "details": ["Sorted list", "O(log n)", "Halves"],
                        },
                        {"title": "Linear search", "details": ["Any list", "O(n)", "One by one"]},
                    ],
                },
            },
            {
                "title": "Check yourself",
                "content": {
                    "format": "quiz",
                    "items": [
                        {
                            "question": "Why does binary search need a sorted list?",
                            "answer": "Only then does one comparison rule out a whole half.",
                        },
                        {
                            "question": "How many comparisons at most for 1,000 items?",
                            "answer": "10, because 2^10 = 1,024.",
                        },
                    ],
                },
            },
        ],
        "arrows": [
            ("Decomposition", "Binary search", "example"),
            ("Decomposition", "Merge sort", "example"),
            ("Binary search", "Binary or linear search?", "compare"),
            ("Merge sort", "Key terms", "terms"),
            ("Binary search", "Check yourself", "practise"),
        ],
    },
    {
        "course": "DS201",
        "name": "Binary Trees",
        "description": "Trees, search trees and the ways to walk through them.",
        "due_days": 18,
        "cards": [
            {
                "title": "What is a tree?",
                "content": {
                    "format": "text",
                    "markdown": "## Tree\n\nA tree is a set of nodes joined by edges, without "
                    "cycles. The top node is the **root**; a node without children is a **leaf**. A "
                    "tree with $n$ nodes always has $n - 1$ edges. In a *binary* tree a node has at "
                    "most two children, called left and right.",
                },
            },
            {
                "title": "Binary search tree",
                "content": {
                    "format": "text",
                    "markdown": "## Binary search tree\n\nEvery key in the left subtree is smaller "
                    "than the node's key, and every key in the right subtree is larger. Searching "
                    "follows one path from the root, so it takes as many steps as the tree is high: "
                    "$O(\\log n)$ when balanced, $O(n)$ when the keys were added in sorted order.",
                },
            },
            {
                "title": "Traversals",
                "content": {
                    "format": "text",
                    "markdown": "## Traversals\n\n- **Preorder**: node, left, right. Copies a tree."
                    "\n- **Inorder**: left, node, right. Gives a search tree's keys in order.\n"
                    "- **Postorder**: left, right, node. Deletes a tree safely.\n- **Level order**: "
                    "row by row, with a queue.\n\nEach visits all $n$ nodes once: $O(n)$.",
                },
            },
        ],
        "arrows": [
            ("What is a tree?", "Binary search tree", "needed for"),
            ("Binary search tree", "Traversals", "needed for"),
        ],
    },
]

# (days from now, hour)
TASKS = [
    {"course": "CT101", "title": "Lab 3: binary search", "type": "lab", "due": (4, 23),
     "est_hours": 3, "priority": "high"},
    {"course": "CT101", "title": "Midterm exam", "type": "exam", "due": (9, 8),
     "est_hours": 6, "priority": "normal"},
    {"course": "DS201", "title": "Tree traversal assignment", "type": "assignment", "due": (7, 23),
     "est_hours": 4, "priority": "normal"},
]  # fmt: skip

MC, TF, SHORT = "multiple_choice", "true_false", "short_answer"
YES_NO = ["true", "false"]

# (card title, type, question, options, right answer, explanation)
EXAMS = [
    {
        "title": "Sample exam: Divide and Conquer",
        "book": "Divide and Conquer",
        "wrong": (2, 5),  # finished once, with these two answers wrong
        "questions": [
            ("Decomposition", MC, "What does decomposition mean?",
             ["Splitting a problem into smaller parts", "Running a program faster",
              "Removing comments from code", "Sorting a list in place"],
             "Splitting a problem into smaller parts", "Each part is then solved on its own."),
            ("Binary search", TF, "Binary search needs a sorted list.", YES_NO, "true",
             "Without order, one comparison cannot rule out a half."),
            ("Binary search", MC, "At most how many comparisons does binary search need for 1,000 items?",
             ["10", "100", "500", "1,000"], "10", "2^10 = 1,024 is the first power above 1,000."),
            ("Merge sort", MC, "What is the running time of merge sort?",
             ["O(n log n)", "O(n)", "O(log n)", "O(n^3)"], "O(n log n)",
             "There are log n levels and each merges n items."),
            ("Merge sort", TF, "Merge sort keeps equal items in their old order.", YES_NO, "true",
             "It is a stable sort."),
            ("Merge sort", MC, "What is the base case of merge sort?",
             ["A list of one item", "A sorted list of any length", "A list of two halves",
              "A list with equal items"], "A list of one item", "One item is already sorted."),
        ],
    },
    {
        "title": "Sample exam: Binary Trees",
        "book": "Binary Trees",
        "wrong": None,  # ready to take
        "questions": [
            ("What is a tree?", MC, "How many edges does a tree with 8 nodes have?",
             ["7", "8", "9", "16"], "7", "A tree with n nodes has n - 1 edges."),
            ("What is a tree?", TF, "A leaf is a node without children.", YES_NO, "true",
             "This is the definition of a leaf."),
            ("Binary search tree", MC, "Where are the smaller keys of a binary search tree?",
             ["In the left subtree", "In the right subtree", "At the root", "In the leaves only"],
             "In the left subtree", "Smaller keys go left and larger keys go right."),
            ("Traversals", MC, "Which traversal gives a search tree's keys in order?",
             ["Inorder", "Preorder", "Postorder", "Level order"], "Inorder",
             "It visits the left subtree, then the node, then the right subtree."),
            ("Traversals", SHORT, "Which data structure does a level order traversal use?", [],
             "queue", "Nodes are visited in the order in which they were found."),
        ],
    },
]  # fmt: skip

# Questions of the Quiz game: (book, card title, type, question, options, right answer, why)
QUIZ = [
    ("Divide and Conquer", "Decomposition", MC, "Which step comes last in divide and conquer?",
     ["Combine", "Divide", "Conquer", "Repeat"], "Combine", "Small answers become the full answer."),
    ("Divide and Conquer", "Decomposition", TF, "The parts of a good decomposition can be tested alone.",
     YES_NO, "true", "Each has a clear input and output."),
    ("Divide and Conquer", "Binary search", MC, "The middle item is smaller than x. Where do you look?",
     ["In the right half", "In the left half", "In both halves", "At the first item"],
     "In the right half", "Everything on the left is smaller still."),
    ("Divide and Conquer", "Binary search", TF, "Binary search always works on an unsorted list.",
     YES_NO, "false", "The half that is thrown away could hold the value."),
    ("Divide and Conquer", "Merge sort", MC, "How much extra memory does merge sort need?",
     ["Space for n items", "None", "Space for one item", "Space for n squared items"],
     "Space for n items", "The merge step writes to a second list."),
    ("Divide and Conquer", "Merge sort", TF, "Merge sort splits the list into two halves.",
     YES_NO, "true", "Each half is sorted, then both are merged."),
    ("Binary Trees", "What is a tree?", MC, "What is the top node of a tree called?",
     ["Root", "Leaf", "Edge", "Queue"], "Root", "Every other node hangs below it."),
    ("Binary Trees", "What is a tree?", TF, "A tree can contain a cycle.", YES_NO, "false",
     "A tree has no cycles by definition."),
    ("Binary Trees", "Binary search tree", MC, "How long does a search take in a balanced tree?",
     ["O(log n)", "O(n)", "O(n log n)", "O(n squared)"], "O(log n)",
     "The number of steps is the height of the tree."),
    ("Binary Trees", "Traversals", TF, "Postorder visits the node before its children.",
     YES_NO, "false", "It visits both subtrees first, then the node."),
]  # fmt: skip
