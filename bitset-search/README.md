# Three-hit interval searches

**Submitted by Hrishikesh Huilgolkar**

[Completed runs](results.jsonl) records one exact search per interval length. Each run asks whether distinct jump sizes of at least two can cover the row exactly once, with at least three landings per selected jump size. Every allowed jump size is included. Each record gives the elapsed seconds and the actual number of CPU workers.

For each stone and jump size there is at most one possible residue class. The C++ solver stores the possible jump sizes at each unfilled stone as bits. When a class is selected, it removes all classes that overlap it or use its jump size. It branches on the unfilled stone with the fewest options and discards a branch as soon as any unfilled stone has zero options. Reversing a row exchanges its endpoints, so it suffices to keep the orientation in which the jump at the left endpoint is at most the jump at the right. Independent workers share the immutable compatibility tables and exhaust disjoint branches.

An `UNSAT` entry means the program exhausted the row. A `SAT` entry provides zero-based first landings and jump sizes that can be checked directly. An `UNKNOWN` entry means the time budget expired. The negative results are solver reports and have no separate proof traces. Each run concerns its specified length.

## Reproduce

From this directory, build with a C++20 compiler and run the small-instance check. The following example is for an x86 CPU with AVX2. Omit `-mavx2 -mpopcnt` for a portable build.

```sh
c++ -O3 -std=c++20 -pthread -mavx2 -mpopcnt bitset.cpp -o bitset
python3 check_small.py ./bitset --workers 1
./bitset 108 3 2 600 8
```

On Windows, the corresponding Visual Studio x64 build is `cl /O2 /EHsc /std:c++20 /arch:AVX2 bitset.cpp`. The arguments are length, minimum hits, minimum jump, time budget in seconds and worker count. The program exits with 0 for `SAT`, 1 for `UNSAT` and 2 for an unfinished run or invalid input. The Python check reconstructs every positive witness and compares small instances with a separate set-based search.

The eight-worker entries use the [original solver revision](https://github.com/hrishikeshio/irdcs-three-hits/blob/d90321cdedb679f2cc43ce05135862b3e69f9e9d/bitset-search/bitset.cpp). The extended implementation accepts up to 14 workers, supports up to 256 stones and retains the original bit layout through 120. Use a positive time budget for a bounded run. A budget of zero explicitly runs the selected row until completion or cancellation.

On the same 100-stone case with minimum jump two, eight physical cores took 2.59 seconds and fourteen took 1.62 seconds (medians of three runs). Each run visited 162,157,337 states using the same executable. All 96 small reference cases and the timeout check also passed with 14 workers.

## Prior results

Myerson, Poon and Simpson posed the problem. Josiah Wilson's project reported a computational exclusion through length 107. Vadim Manannikov published a certificate-checked exclusion at 108. Our run at 108 independently reproduces that outcome. [Original question](https://mathoverflow.net/a/463030) · [Earlier search](https://github.com/Aperturesurvivor/irdcs-three-hits#current-computational-result) · [Manannikov’s certificates](https://doi.org/10.5281/zenodo.22946024)
