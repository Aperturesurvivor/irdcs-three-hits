// C++20. Arguments: length, minimum hits, minimum jump, timeout in seconds, optional workers.
// Coordinates and printed first landings count from zero.
// Windows x64 developer shell: cl /O2 /EHsc /std:c++20 /arch:AVX2 bitset.cpp
// GCC/Clang on x86 with AVX2: c++ -O3 -mavx2 -mpopcnt -pthread -std=c++20 bitset.cpp -o bitset
// Omit the architecture flags for the portable version.
#include <algorithm>
#include <array>
#include <atomic>
#include <bit>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <memory>
#include <string>
#include <thread>
#include <type_traits>
#include <vector>
#if defined(__AVX2__)
#include <immintrin.h>
#endif

using Word = std::uint64_t;
using Clock = std::chrono::steady_clock;
template<int MaxLength, int Words>
class Search {
    static constexpr int Blocks = (MaxLength+63)/64;
    using Sites = std::array<Word, Blocks>;
    struct Pattern {
        int first, jump;
        Sites sites{};
    };
    static bool contains(const Sites& sites, int p) {
        return (sites[p / 64] >> (p % 64)) & 1;
    }
    using Domain = std::array<Word, Words>;
    using Board = std::array<Domain, MaxLength>;
    using Prefix = std::array<int, 2>;
    struct Job {
        Board board;
        Sites unfilled;
        int pivot;
        Prefix prefix;
    };
    struct alignas(64) Worker {
        std::uint64_t visited = 0;
        int status = 0;
        std::vector<int> path;
        std::vector<Board> layers;
    };
    int length, minJump, maxDepth;
    Clock::time_point deadline;
    std::vector<Pattern> patterns;
    std::vector<Board> compatible;
    std::array<std::array<int, MaxLength>, MaxLength> lookup{};
    Board initial{};
    bool prepared = false;
    Worker result;
    std::atomic<bool> stopped{false};

    bool conflict(const Pattern& a, const Pattern& b) const {
        if (a.jump == b.jump) return true;
        for (int i=0; i<Blocks; ++i) {
            if (a.sites[i] & b.sites[i]) return true;
        }
        // Reversing the whole interval gives a cover whose jump at its
        // left end is at most that at the right end.
        return (contains(a.sites, 0) && contains(b.sites, length-1) && a.jump > b.jump)
            || (contains(b.sites, 0) && contains(a.sites, length-1) && b.jump > a.jump);
    }

    // Return the unfilled site with the fewest legal jumps, or -1 if any
    // unfilled site has no legal jump. Only unfilled sites can become pivots.
    int filter_and_pick(const Board& parent, const Board& filter, const Sites& remaining,
                        Board& child) const {
        int best = 64 * Words + 1;
        int pivot = -1;
#if defined(__AVX2__)
        if constexpr (Words == 1) {
            static_assert(MaxLength % 4 == 0 && sizeof(Domain) == sizeof(Word));
            // Check four sites together before counting any options. The final
            // group may include padding sites, which have no bits in remaining.
            for (int p = 0; p < length; p += 4) {
                auto old = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(&parent[p]));
                auto allowed = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(&filter[p]));
                auto legal = _mm256_and_si256(old, allowed);
                _mm256_storeu_si256(reinterpret_cast<__m256i*>(&child[p]), legal);
                auto empty = _mm256_cmpeq_epi64(legal, _mm256_setzero_si256());
                auto empty_sites = _mm256_movemask_pd(_mm256_castsi256_pd(empty));
                if ((remaining[p / 64] >> (p % 64)) & empty_sites) return -1;
            }
            for (int block = 0; block < Blocks; ++block) {
                Word positions = remaining[block];
                while (positions) {
                    int p = 64 * block + std::countr_zero(positions);
                    positions &= positions - 1;
                    int count = std::popcount(child[p][0]);
                    if (count == 1) return p;
                    if (count < best) { best = count; pivot = p; }
                }
            }
            return pivot;
        }
#endif
        for (int block = 0; block < Blocks; ++block) {
            Word positions = remaining[block];
            while (positions) {
                int p = 64 * block + std::countr_zero(positions);
                positions &= positions - 1;
                int count = 0;
                for (int j = 0; j < Words; ++j) {
                    child[p][j] = parent[p][j] & filter[p][j];
                    count += std::popcount(child[p][j]);
                }
                if (count == 0) return -1;
                if (count < best) { best = count; pivot = p; }
            }
        }
        return pivot;
    }

    template<bool Split = false>
    int descend(const Board& parent, Sites unfilled, int pivot, Worker& worker,
                std::vector<Job>* jobs=nullptr, Prefix* prefix=nullptr, int depth=0) const {
        if constexpr (Split) {
            if (depth == prefix->size()) {
                jobs->push_back({parent,unfilled,pivot,*prefix});
                return 0;
            }
        }
        if ((++worker.visited & 4095) == 0 &&
            (stopped.load(std::memory_order_relaxed) || Clock::now() >= deadline)) return -1;
        for (int w = 0; w < Words; ++w) {
            Word options = parent[pivot][w];
            while (options) {
                int key = 64*w + std::countr_zero(options);
                options &= options-1;
                int id = lookup[pivot][key];
                const Pattern& selected = patterns[id];
                Sites remaining;
                Word any = 0;
                for (int i=0; i<Blocks; ++i) {
                    remaining[i] = unfilled[i] & ~selected.sites[i];
                    any |= remaining[i];
                }
                if (!any) {
                    worker.path.push_back(id);
                    return 1;
                }
                // Keep small rows on the original stack path. Larger boards
                // have a preallocated heap layer per possible choice depth.
                std::conditional_t<(MaxLength<=120), Board, int> local;
                Board& child = [&]() -> Board& {
                    if constexpr (MaxLength<=120) return local;
                    else return worker.layers[depth];
                }();
                if constexpr (Split) child = {}; // Job snapshots also copy the covered positions.
                int next = filter_and_pick(parent, compatible[id], remaining, child);
                if (next < 0) continue;
                int status;
                if constexpr (Split) {
                    (*prefix)[depth] = id;
                    status = descend<true>(child, remaining, next, worker, jobs, prefix, depth+1);
                } else {
                    status = descend(child, remaining, next, worker, nullptr, nullptr, depth+1);
                }
                if (status) {
                    if (status == 1) worker.path.push_back(id);
                    return status;
                }
            }
        }
        return 0;
    }

    void prepare_worker(Worker& worker) const {
        worker.path.reserve(maxDepth);
        if constexpr (MaxLength>120) worker.layers.resize(maxDepth);
    }

    // Partition once by the first two chosen patterns. Each job starts from
    // disjoint choices, sharing the same immutable compatibility tables.
    int run_parallel(Sites unfilled, int pivot, int workerCount) {
        std::vector<Job> jobs;
        Prefix prefix{};
        int status = descend<true>(initial, unfilled, pivot, result, &jobs, &prefix);
        if (status || jobs.empty()) return status;
        workerCount = std::min(workerCount, static_cast<int>(jobs.size()));
        std::vector<Worker> workers(workerCount);
        for (Worker& worker: workers) prepare_worker(worker);
        std::atomic<std::size_t> nextJob{0};
        std::vector<std::jthread> threads;
        for (Worker& worker : workers) {
            threads.emplace_back([&, target=&worker] {
                while (!stopped.load(std::memory_order_relaxed)) {
                    std::size_t index = nextJob.fetch_add(1, std::memory_order_relaxed);
                    if (index >= jobs.size()) break;
                    const Job& job = jobs[index];
                    target->status = Clock::now() >= deadline ? -1 :
                        descend(job.board, job.unfilled, job.pivot, *target);
                    if (target->status) {
                        if (target->status == 1) {
                            target->path.insert(target->path.end(), job.prefix.rbegin(), job.prefix.rend());
                        }
                        stopped.store(true, std::memory_order_relaxed);
                        break;
                    }
                }
            });
        }
        for (auto& thread : threads) thread.join();
        for (const Worker& worker : workers) {
            result.visited += worker.visited;
            if (worker.status == 1) result.path = worker.path;
            else if (worker.status < 0) status = -1;
        }
        return result.path.empty() ? status : 1;
    }

public:
    Search(int n, int hits, int minMod, Clock::time_point end)
        : length(n), minJump(minMod), maxDepth(n/hits+1), deadline(end) {
        for (int m = minJump; m <= (n-1)/(hits-1); ++m) {
            int key = m-minJump;
            for (int a=0; a<m && a+(hits-1)*m<n; ++a) {
                Pattern row{a,m,{}};
                for (int p=a; p<n; p+=m) {
                    row.sites[p/64] |= Word{1} << (p%64);
                    initial[p][key/64] |= Word{1} << (key%64);
                    lookup[p][key] = static_cast<int>(patterns.size());
                }
                patterns.push_back(row);
            }
        }
        // A position and a jump determine a unique pattern. Removing an
        // incompatible pattern therefore just clears one bit at each of its sites.
        if (Clock::now() >= deadline) return;
        compatible.assign(patterns.size(), initial);
        for (std::size_t i=0; i<patterns.size(); ++i) {
            if ((i & 15)==0 && Clock::now() >= deadline) return;
            for (const auto& b : patterns) {
                if (!conflict(patterns[i], b)) continue;
                int key = b.jump-minJump;
                Word keep = ~(Word{1} << (key%64));
                for (int p=b.first; p<n; p+=b.jump)
                    compatible[i][p][key/64] &= keep;
            }
        }
        prepared = true;
    }

    int run(int workerCount) {
        if (!prepared || Clock::now() >= deadline) return -1;
        prepare_worker(result);
        Sites unfilled{};
        int best = Words*64+1, pivot = 0;
        for (int p=0; p<length; ++p) {
            unfilled[p/64] |= Word{1} << (p%64);
            int count=0;
            for (Word v: initial[p]) count += std::popcount(v);
            if (count < best) {best=count; pivot=p;}
        }
        if (Clock::now() >= deadline) return -1;
        if (workerCount > 1) return run_parallel(unfilled, pivot, workerCount);
        return descend(initial, unfilled, pivot, result);
    }
    void report(int status, Clock::time_point start) const {
        std::cout << "{\"n\":" << length << ",\"status\":\""
                  << (status==1 ? "SAT" : status==0 ? "UNSAT" : "UNKNOWN")
                  << "\",\"nodes\":" << result.visited << ",\"wall_time\":"
                  << std::chrono::duration<double>(Clock::now()-start).count()
                  << ",\"first_jump_pairs\":[";
        for (std::size_t i=0; i<result.path.size(); ++i) {
            const auto& p=patterns[result.path[i]];
            if (i) std::cout << ',';
            std::cout << '[' << p.first << ',' << p.jump << ']';
        }
        std::cout << "]}\n";
    }
};

template<int MaxLength, int Words>
int solve(int n, int hits, int minJump, double seconds, int workers) {
    auto start=Clock::now();
    auto budget=std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(seconds));
    auto end = seconds == 0 ? Clock::time_point::max() : start + budget;
    auto search=std::make_unique<Search<MaxLength,Words>>(n,hits,minJump,end);
    int status=search->run(workers);
    search->report(status,start);
    return status==1 ? 0 : status==0 ? 1 : 2;
}

template<int MaxLength>
int dispatch(int n, int hits, int minJump, double seconds, int workers) {
    int highestBit = (n-1)/(hits-1)-minJump;
    if (highestBit<64) return solve<MaxLength,1>(n,hits,minJump,seconds,workers);
    if constexpr (MaxLength>128) {
        if (highestBit>=192) return solve<MaxLength,4>(n,hits,minJump,seconds,workers);
        if (highestBit>=128) return solve<MaxLength,3>(n,hits,minJump,seconds,workers);
    }
    return solve<MaxLength,2>(n,hits,minJump,seconds,workers);
}

int main(int argc, char** argv) {
    if (argc!=5 && argc!=6) {
        std::cerr << "Usage: bitset length min-hits min-jump seconds [workers from 1 to 14]\n";
        return 2;
    }
    int n=std::atoi(argv[1]), hits=std::atoi(argv[2]), minJump=std::atoi(argv[3]);
    char* afterSeconds = nullptr;
    double seconds = std::strtod(argv[4], &afterSeconds);
    int workers=argc==6 ? std::atoi(argv[5]) : 1;
    if (n<1 || n>256 || hits<2 || hits>256 || minJump<2 ||
        minJump>256 || afterSeconds == argv[4] || *afterSeconds != '\0' ||
        !(seconds>=0 && seconds<=86400) || workers<1 || workers>14) {
        std::cerr << "Length must be 1..256, hits and jump 2..256, timeout 0..86400 (0 means unlimited), workers 1..14.\n";
        return 2;
    }
    try {
        if (n<=120) return dispatch<120>(n,hits,minJump,seconds,workers);
        if (n<=128) return dispatch<128>(n,hits,minJump,seconds,workers);
        if (n<=192) return dispatch<192>(n,hits,minJump,seconds,workers);
        return dispatch<256>(n,hits,minJump,seconds,workers);
    } catch (const std::exception& e) {
        std::cerr << "Search incomplete: " << e.what() << '\n';
        std::cout << "{\"n\":" << n << ",\"status\":\"UNKNOWN\"}\n";
        return 2;
    }
}
