#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <numeric>
#include <random>
#include <string>
#include <vector>

struct Candidate {
    int first;
    int modulus;
    std::vector<int> hits;
};

struct Search {
    int n;
    int min_modulus;
    std::chrono::steady_clock::time_point deadline;
    std::uint64_t restart_nodes;
    std::uint64_t nodes = 0;
    std::uint64_t next_restart = 0;
    std::uint64_t restarts = 0;
    std::uint64_t rng_state;
    bool use_lookahead;
    int best_covered = 0;
    std::vector<Candidate> candidates;
    std::vector<std::vector<int>> by_first;
    std::vector<unsigned char> covered;
    std::vector<unsigned char> used_modulus;
    std::vector<int> chosen;
    std::vector<int> solution;
    std::vector<int> best_partial;

    std::uint64_t random_u64() {
        rng_state ^= rng_state << 13;
        rng_state ^= rng_state >> 7;
        rng_state ^= rng_state << 17;
        return rng_state;
    }

    bool timed_out() const {
        return std::chrono::steady_clock::now() >= deadline;
    }

    bool valid(int index) const {
        const auto& candidate = candidates[index];
        if (used_modulus[candidate.modulus]) return false;
        for (int value : candidate.hits) {
            if (covered[value]) return false;
        }
        return true;
    }

    int next_option_count() const {
        int first = 1;
        while (first <= n && covered[first]) ++first;
        if (first > n) return 1000000000;
        if (first > n / 3) return 0;
        int count = 0;
        for (int index : by_first[first]) {
            if (valid(index)) ++count;
        }
        return count;
    }

    // 1 = solution, 0 = exhausted branch, -1 = restart/time boundary.
    int dfs(int covered_count) {
        ++nodes;
        if ((nodes & 0x3ffff) == 0 && timed_out()) return -1;
        if (nodes >= next_restart) return -1;
        if (covered_count > best_covered) {
            best_covered = covered_count;
            best_partial = chosen;
        }
        if (covered_count == n) {
            if (chosen.size() >= 2) {
                solution = chosen;
                return 1;
            }
            return 0;
        }

        int first = 1;
        while (first <= n && covered[first]) ++first;
        if (first > n / 3) return 0;

        std::vector<int> options;
        for (int index : by_first[first]) {
            if (valid(index)) options.push_back(index);
        }
        if (options.empty()) return 0;

        std::shuffle(options.begin(), options.end(), std::mt19937_64(random_u64()));
        if (use_lookahead) {
            std::vector<std::pair<int, int>> scored;
            scored.reserve(options.size());
            for (int index : options) {
                const auto& candidate = candidates[index];
                used_modulus[candidate.modulus] = 1;
                for (int value : candidate.hits) covered[value] = 1;
                scored.push_back({next_option_count(), index});
                for (int value : candidate.hits) covered[value] = 0;
                used_modulus[candidate.modulus] = 0;
            }
            std::stable_sort(
                scored.begin(), scored.end(),
                [](const auto& left, const auto& right) {
                    return left.first > right.first;
                }
            );
            options.clear();
            for (const auto& [score, index] : scored) {
                if (score > 0) options.push_back(index);
            }
        }
        for (int index : options) {
            const auto& candidate = candidates[index];
            used_modulus[candidate.modulus] = 1;
            for (int value : candidate.hits) covered[value] = 1;
            chosen.push_back(index);

            int status = dfs(covered_count + static_cast<int>(candidate.hits.size()));
            if (status == 1) return 1;

            chosen.pop_back();
            for (int value : candidate.hits) covered[value] = 0;
            used_modulus[candidate.modulus] = 0;
            if (status == -1) return -1;
        }
        return 0;
    }

    void build_candidates() {
        by_first.resize(n + 1);
        for (int first = 1; first <= n / 3; ++first) {
            int low = std::max(min_modulus, first);
            int high = (n - first) / 2;
            for (int modulus = low; modulus <= high; ++modulus) {
                Candidate candidate{first, modulus, {}};
                for (int value = first; value <= n; value += modulus) {
                    candidate.hits.push_back(value);
                }
                int index = static_cast<int>(candidates.size());
                candidates.push_back(std::move(candidate));
                by_first[first].push_back(index);
            }
        }
    }

    bool run() {
        build_candidates();
        covered.assign(n + 1, 0);
        used_modulus.assign(n + 1, 0);
        while (!timed_out()) {
            ++restarts;
            next_restart = nodes + restart_nodes;
            std::fill(covered.begin(), covered.end(), 0);
            std::fill(used_modulus.begin(), used_modulus.end(), 0);
            chosen.clear();
            if (dfs(0) == 1) return true;
        }
        return false;
    }

    void print_json(bool found, double seconds, bool summary_only) const {
        std::cout << "{\"n\":" << n
                  << ",\"status\":\"" << (found ? "SAT" : "UNKNOWN") << "\""
                  << ",\"min_modulus\":" << min_modulus
                  << ",\"candidate_count\":" << candidates.size()
                  << ",\"nodes\":" << nodes
                  << ",\"restarts\":" << restarts
                  << ",\"best_covered\":" << best_covered
                  << ",\"wall_time\":" << seconds;
        const auto& selected = (found || !summary_only) ? (found ? solution : best_partial) : solution;
        std::cout << ",\"certificate\":[";
        for (std::size_t i = 0; i < selected.size(); ++i) {
            if (i) std::cout << ',';
            const auto& c = candidates[selected[i]];
            std::cout << "{\"residue\":" << (c.first % c.modulus)
                      << ",\"modulus\":" << c.modulus << ",\"hits\":[";
            for (std::size_t j = 0; j < c.hits.size(); ++j) {
                if (j) std::cout << ',';
                std::cout << c.hits[j];
            }
            std::cout << "]}";
        }
        std::cout << "]}\n";
    }
};

int main(int argc, char** argv) {
    int n = 300;
    int seconds = 60;
    int min_modulus = 3;
    std::uint64_t seed = 1;
    std::uint64_t restart_nodes = 100000;
    bool use_lookahead = false;
    bool summary_only = false;
    for (int i = 1; i < argc; ++i) {
        std::string arg = argv[i];
        auto next = [&]() -> const char* {
            if (++i >= argc) std::exit(2);
            return argv[i];
        };
        if (arg == "--n") n = std::atoi(next());
        else if (arg == "--seconds") seconds = std::atoi(next());
        else if (arg == "--min-modulus") min_modulus = std::atoi(next());
        else if (arg == "--seed") seed = std::strtoull(next(), nullptr, 10);
        else if (arg == "--restart-nodes") restart_nodes = std::strtoull(next(), nullptr, 10);
        else if (arg == "--lookahead") use_lookahead = true;
        else if (arg == "--summary-only") summary_only = true;
        else return 2;
    }
    auto start = std::chrono::steady_clock::now();
    Search search{
        n,
        min_modulus,
        start + std::chrono::seconds(seconds),
        restart_nodes,
        0,
        0,
        0,
        seed ? seed : 1,
        use_lookahead,
    };
    bool found = search.run();
    double elapsed = std::chrono::duration<double>(
        std::chrono::steady_clock::now() - start
    ).count();
    search.print_json(found, elapsed, summary_only);
    return found ? 0 : 1;
}
