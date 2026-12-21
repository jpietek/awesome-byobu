/* Stream the shared cache. All clients see rates from the same sample. */
#include <limits.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static volatile sig_atomic_t done;
static void stop(int sig) { (void)sig; done = 1; }

/* The renderer uses single-cell glyphs and tmux style sequences. */
static size_t cells(const char *p) {
    size_t count = 0;
    for (; *p; ++p) {
        if (p[0] == '#' && p[1] == '[') {
            const char *end = strchr(p, ']');
            if (end) {
                p = end;
                continue;
            }
        }
        if (*p != '\n' && ((unsigned char)*p & 0xc0) != 0x80)
            ++count;
    }
    return count;
}

static int emit(const char *path, size_t width) {
    struct stat st;
    if (stat(path, &st)) return 0;
    double age = difftime(time(NULL), st.st_mtime);
    if (age < 0 || age > 5) return 0;
    FILE *f = fopen(path, "r");
    if (!f) return 0;
    char *line = NULL;
    size_t size = 0;
    int printed = 0;
    /* Reserve the left badge, spacing and the date at the right. */
    while (getline(&line, &size, f) >= 0) {
        if (cells(line) + 20 <= width) {
            fputs(line, stdout);
            printed = 1;
            break;
        }
    }
    if (!printed && feof(f)) {
        /* On very small clients leave room for the clock. */
        putchar('\n');
        printed = 1;
    }
    free(line);
    fclose(f);
    return printed;
}

int main(int argc, char **argv) {
    if (argc < 2) {
        fputs("Usage: tmux-metrics-status CACHE_FILE [COLUMNS] [--once]\n", stderr);
        return 2;
    }
    int once = !strcmp(argv[argc - 1], "--once");
    int columns = argc - once > 2 ? atoi(argv[2]) : 0;
    size_t width = columns > 0 ? (size_t)columns : INT_MAX;
    signal(SIGTERM, stop);
    signal(SIGINT, stop);
    do {
        if (!emit(argv[1], width))
            puts("#[fg=#111827,bg=#facc15] stats unavailable/stale #[default]");
        fflush(stdout);
        if (!once) usleep(500000);
    } while (!once && !done);
    return 0;
}
