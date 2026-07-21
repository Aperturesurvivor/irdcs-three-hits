#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <random>
#include <string>
#include <vector>

struct Candidate {
    int residue;
    int modulus;
    std::vector<int> hits;
};

class DancingLinks {
public:
    DancingLinks(int primary_columns, int total_columns)
        : primary_count(primary_columns), column_count(total_columns) {
        int headers = total_columns + 1;
        left.resize(headers);
        right.resize(headers);
        up.resize(headers);
        down.resize(headers);
        column.resize(headers);
        row_id.resize(headers, -1);
        size.resize(headers, 0);
        for (int c = 0; c <= total_columns; ++c) {
            left[c] = right[c] = up[c] = down[c] = c;
            column[c] = c;
        }
        right[0] = primary_columns ? 1 : 0;
        left[0] = primary_columns;
        for (int c = 1; c <= primary_columns; ++c) {
            left[c] = c - 1;
            right[c] = (c == primary_columns ? 0 : c + 1);
        }
    }

    void add_row(
        int id,
        const std::vector<int>& columns,
        int left_boundary_modulus,
        int right_boundary_modulus
    ) {
        if (static_cast<int>(boundary_left.size()) <= id) {
            boundary_left.resize(id + 1, 0);
            boundary_right.resize(id + 1, 0);
        }
        boundary_left[id] = left_boundary_modulus;
        boundary_right[id] = right_boundary_modulus;
        int first_node = -1;
        int previous = -1;
        for (int c : columns) {
            int node = static_cast<int>(column.size());
            column.push_back(c);
            row_id.push_back(id);
            size.push_back(0);
            up.push_back(up[c]);
            down.push_back(c);
            down[up[c]] = node;
            up[c] = node;
            ++size[c];

            left.push_back(previous == -1 ? node : previous);
            right.push_back(node);
            if (previous != -1) right[previous] = node;
            else first_node = node;
            previous = node;
        }
        if (first_node != -1) {
            right[previous] = first_node;
            left[first_node] = previous;
        }
    }

    void set_deadline(std::chrono::steady_clock::time_point value) {
        deadline = value;
    }

    int search() {
        if ((nodes++ & 0x3ffff) == 0 && std::chrono::steady_clock::now() >= deadline)
            return -1;
        if (right[0] == 0) return chosen_rows.size() >= 2 ? 1 : 0;

        int chosen_column = right[0];
        for (int c = right[chosen_column]; c != 0; c = right[c]) {
            if (size[c] < size[chosen_column]) chosen_column = c;
        }
        if (size[chosen_column] == 0) return 0;

        cover(chosen_column);
        for (int row_node = down[chosen_column]; row_node != chosen_column;
             row_node = down[row_node]) {
            int id = row_id[row_node];
            int saved_left = selected_left_modulus;
            int saved_right = selected_right_modulus;
            if (boundary_left[id]) selected_left_modulus = boundary_left[id];
            if (boundary_right[id]) selected_right_modulus = boundary_right[id];
            if (selected_left_modulus && selected_right_modulus &&
                selected_left_modulus > selected_right_modulus) {
                selected_left_modulus = saved_left;
                selected_right_modulus = saved_right;
                continue;
            }

            chosen_rows.push_back(id);
            for (int node = right[row_node]; node != row_node; node = right[node])
                cover(column[node]);

            int status = search();
            if (status == 1) return 1;

            for (int node = left[row_node]; node != row_node; node = left[node])
                uncover(column[node]);
            chosen_rows.pop_back();
            selected_left_modulus = saved_left;
            selected_right_modulus = saved_right;
            if (status == -1) {
                uncover(chosen_column);
                return -1;
            }
        }
        uncover(chosen_column);
        return 0;
    }

    const std::vector<int>& solution() const { return chosen_rows; }
    std::uint64_t node_count() const { return nodes; }

private:
    int primary_count;
    int column_count;
    std::vector<int> left, right, up, down, column, row_id, size;
    std::vector<int> chosen_rows;
    std::vector<int> boundary_left, boundary_right;
    int selected_left_modulus = 0;
    int selected_right_modulus = 0;
    std::uint64_t nodes = 0;
    std::chrono::steady_clock::time_point deadline;

    void cover(int c) {
        if (c <= primary_count) {
            right[left[c]] = right[c];
            left[right[c]] = left[c];
        }
        for (int row = down[c]; row != c; row = down[row]) {
            for (int node = right[row]; node != row; node = right[node]) {
                down[up[node]] = down[node];
                up[down[node]] = up[node];
                --size[column[node]];
            }
        }
    }

    void uncover(int c) {
        for (int row = up[c]; row != c; row = up[row]) {
            for (int node = left[row]; node != row; node = left[node]) {
                ++size[column[node]];
                down[up[node]] = node;
                up[down[node]] = node;
            }
        }
        if (c <= primary_count) {
            right[left[c]] = c;
            left[right[c]] = c;
        }
    }
};

int main(int argc, char** argv) {
    int n = 100;
    int seconds = 60;
    int min_hits = 3;
    int min_modulus = 3;
    int required_modulus = 0;
    std::uint64_t seed = 1;
    for (int i = 1; i < argc; ++i) {
        std::string arg = argv[i];
        auto next = [&]() -> const char* {
            if (++i >= argc) std::exit(2);
            return argv[i];
        };
        if (arg == "--n") n = std::atoi(next());
        else if (arg == "--seconds") seconds = std::atoi(next());
        else if (arg == "--min-hits") min_hits = std::atoi(next());
        else if (arg == "--min-modulus") min_modulus = std::atoi(next());
        else if (arg == "--require-modulus") required_modulus = std::atoi(next());
        else if (arg == "--seed") seed = std::strtoull(next(), nullptr, 10);
        else return 2;
    }

    auto started = std::chrono::steady_clock::now();
    std::vector<Candidate> candidates;
    if (min_hits < 2) return 2;
    for (int modulus = min_modulus; modulus <= (n - 1) / (min_hits - 1); ++modulus) {
        for (int first = 1; first <= modulus; ++first) {
            std::vector<int> hits;
            for (int value = first; value <= n; value += modulus) hits.push_back(value);
            if (static_cast<int>(hits.size()) >= min_hits)
                candidates.push_back({first % modulus, modulus, hits});
        }
    }
    std::mt19937_64 rng(seed);
    std::shuffle(candidates.begin(), candidates.end(), rng);

    int primary_columns = n + (required_modulus ? 1 : 0);
    DancingLinks dlx(primary_columns, primary_columns + n);
    for (int id = 0; id < static_cast<int>(candidates.size()); ++id) {
        std::vector<int> columns = candidates[id].hits;
        if (candidates[id].modulus == required_modulus) columns.push_back(n + 1);
        columns.push_back(primary_columns + candidates[id].modulus);
        int left_boundary_modulus =
            std::find(candidates[id].hits.begin(), candidates[id].hits.end(), 1) !=
                    candidates[id].hits.end()
                ? candidates[id].modulus
                : 0;
        int right_boundary_modulus =
            std::find(candidates[id].hits.begin(), candidates[id].hits.end(), n) !=
                    candidates[id].hits.end()
                ? candidates[id].modulus
                : 0;
        dlx.add_row(id, columns, left_boundary_modulus, right_boundary_modulus);
    }
    dlx.set_deadline(started + std::chrono::seconds(seconds));
    int status = dlx.search();
    double elapsed = std::chrono::duration<double>(
        std::chrono::steady_clock::now() - started
    ).count();

    std::cout << "{\"n\":" << n
              << ",\"min_hits\":" << min_hits
              << ",\"min_modulus\":" << min_modulus
              << ",\"required_modulus\":" << required_modulus
              << ",\"status\":\"" << (status == 1 ? "SAT" : status == 0 ? "UNSAT" : "UNKNOWN") << "\""
              << ",\"candidate_count\":" << candidates.size()
              << ",\"nodes\":" << dlx.node_count()
              << ",\"wall_time\":" << elapsed
              << ",\"certificate\":[";
    if (status == 1) {
        auto selected = dlx.solution();
        std::sort(selected.begin(), selected.end(), [&](int a, int b) {
            return candidates[a].hits.front() < candidates[b].hits.front();
        });
        for (std::size_t i = 0; i < selected.size(); ++i) {
            if (i) std::cout << ',';
            const auto& c = candidates[selected[i]];
            std::cout << "{\"residue\":" << c.residue
                      << ",\"modulus\":" << c.modulus << ",\"hits\":[";
            for (std::size_t j = 0; j < c.hits.size(); ++j) {
                if (j) std::cout << ',';
                std::cout << c.hits[j];
            }
            std::cout << "]}";
        }
    }
    std::cout << "]}\n";
    return status == 1 ? 0 : status == 0 ? 1 : 2;
}
