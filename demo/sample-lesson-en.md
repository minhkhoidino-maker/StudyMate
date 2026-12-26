# Chapter 5: Hash tables

## The idea

A hash table stores pairs of a key and a value. A hash function turns the key into a number, and that number, modulo the size of the table, says which slot the pair goes to. To find a value, the table computes the same number again and looks in the same slot. On average, adding, finding and removing take O(1) time, because the number of items does not matter. The price is memory: a table keeps empty slots so that keys rarely share one.

## Hash functions

A good hash function gives the same number for the same key every time, spreads the keys evenly over the slots, and is fast to compute. For a short text, a common choice reads the letters one by one and computes h = h × 31 + code of the letter. A bad function sends many keys to the same slot. For example, using only the first letter of a name puts every name that starts with N in one slot.

## Collisions

A collision happens when two different keys get the same slot. With chaining, each slot holds a small list, and the pair is added to that list. With open addressing, the table looks for the next free slot by a fixed rule, for example the slot right after. Chaining is simpler and works when the table is nearly full. Open addressing uses memory better and is often faster, but removing an item needs care: the slot must be marked as deleted, not empty, or later searches stop too early.

## Load factor

The load factor is the number of items divided by the number of slots. When it grows, collisions become common and operations slow down. Most tables therefore grow when the load factor passes about 0.7: they make a table twice as large and insert every item again. One such step takes O(n) time, but it happens rarely, so the average cost of an insertion stays O(1). In the worst case, when every key falls in one slot, a search takes O(n).
