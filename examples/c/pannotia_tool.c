/* pannotia_tool: the command-line program shipped with the Pannotia library (bin/pannotia of the release). It uses only
 * pannotia.h and the shared library, so a drawing tool that may not load a closed library (a GPL add-on) can run it as a
 * separate program and read the file it writes.
 * Copyright 2026 the authors of Pannotia. SPDX-License-Identifier: MIT (the file LICENSE beside it).
 *
 *   pannotia --world WORLD [--load SAVE] [--years N] [--months M] [--save SAVE] [--out FILE [--layers a,b,...]] [--list]
 *
 *   --world WORLD  a world file of the release (in its folder worlds, files ending in .pnw)
 *   --load SAVE    go on from a state saved by --save from the same world file
 *   --years N      step N years; then --months M steps M months (the 13th month is the next year)
 *   --save SAVE    save the state after the steps
 *   --out FILE     write the layers as a fields file: "PNFIELD1", int32 nx, ny, float64 cell size (m), int32 count, then
 *                  per layer a 32-byte name and nx * ny float32 (cell (x, y) at y * nx + x); every layer of every group
 *                  (the 12-month layers as <kind>_m00 .. <kind>_m11), or only the --layers named; a layer that needs a
 *                  stepped year is left out before the first step
 *   --list         print the groups and their layers
 * Exit 1 and a message on stderr when anything fails.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "pannotia.h"

static pannotia_world* g_w = NULL;

static int die(const char* what) {
    fprintf(stderr, "%s: %s\n", what, g_w ? pannotia_last_error(g_w) : "");
    if (g_w) pannotia_destroy(g_w);
    return 1;
}

static void say(const char* what) {
    int64_t year = 0;
    int month = 0;
    uint64_t h = 0;
    pannotia_time(g_w, &year, &month);
    pannotia_hash(g_w, &h);
    printf("%s: year %lld, month %d, hash %016llx\n", what, (long long)year, month, (unsigned long long)h);
    fflush(stdout);
}

static int wanted(const char* list, const char* name) {
    size_t n = strlen(name);
    const char* p = list;
    while (p && *p) {
        const char* e = strchr(p, ',');
        size_t k = e ? (size_t)(e - p) : strlen(p);
        if (k == n && strncmp(p, name, n) == 0) return 1;
        p = e ? e + 1 : NULL;
    }
    return 0;
}

static int put_layer(FILE* f, const char* name, float* buf, size_t count, int* written) {
    int r = pannotia_get_layer(g_w, name, buf, count);
    if (r == PANNOTIA_NOT_YET) return 0;
    if (r != PANNOTIA_OK) return -1;
    char nm[32];
    memset(nm, 0, sizeof nm);
    strncpy(nm, name, 31);
    if (fwrite(nm, 1, 32, f) != 32 || fwrite(buf, sizeof(float), count, f) != count) return -1;
    ++*written;
    return 0;
}

int main(int argc, char** argv) {
    const char *world = NULL, *load = NULL, *save = NULL, *out = NULL, *layers = NULL;
    long years = 0, months = 0;
    int list = 0;
    for (int i = 1; i < argc; ++i) {
        const char* a = argv[i];
        int has = i + 1 < argc;
        if (strcmp(a, "--world") == 0 && has) world = argv[++i];
        else if (strcmp(a, "--load") == 0 && has) load = argv[++i];
        else if (strcmp(a, "--save") == 0 && has) save = argv[++i];
        else if (strcmp(a, "--out") == 0 && has) out = argv[++i];
        else if (strcmp(a, "--layers") == 0 && has) layers = argv[++i];
        else if (strcmp(a, "--years") == 0 && has) years = strtol(argv[++i], NULL, 10);
        else if (strcmp(a, "--months") == 0 && has) months = strtol(argv[++i], NULL, 10);
        else if (strcmp(a, "--list") == 0) list = 1;
        else {
            fprintf(stderr, "unknown or incomplete option %s\n", a);
            return 1;
        }
    }
    if (list) {
        for (int g = 0; g < pannotia_group_count(); ++g) {
            printf("%s: %s\n", pannotia_group_name(g), pannotia_group_about(g));
            for (int l = 0; l < pannotia_layer_count(g); ++l)
                printf("    %-20s %-12s%s\n", pannotia_layer_name(g, l), pannotia_layer_unit(g, l),
                       (pannotia_layer_flags(g, l) & PANNOTIA_LAYER_AFTER_STEP) ? " after a step" : "");
        }
        if (!world) return 0;
    }
    if (!world || years < 0 || months < 0 || (layers && !out)) {
        fprintf(stderr, "usage: pannotia --world WORLD [--load SAVE] [--years N] [--months M] [--save SAVE] [--out FILE [--layers a,b]] [--list]\n");
        return 1;
    }
    if (pannotia_api_version() != PANNOTIA_API_VERSION) {
        fprintf(stderr, "the library is of API version %d, this program of %d\n", pannotia_api_version(), PANNOTIA_API_VERSION);
        return 1;
    }
    if (pannotia_create(&g_w) != PANNOTIA_OK) return die("cannot create a world");
    if ((load ? pannotia_open_saved(g_w, world, load) : pannotia_open(g_w, world)) != PANNOTIA_OK) return die("cannot open");
    int nx = 0, ny = 0;
    double cell_m = 0.0;
    pannotia_size(g_w, &nx, &ny, &cell_m);
    printf("world %d x %d cells of %.0f m\n", nx, ny, cell_m);
    say(load ? "opened with the saved state" : "opened");
    for (long k = 0; k < years; ++k) {
        if (pannotia_step_year(g_w) != PANNOTIA_OK) return die("year step");
        say("year stepped");
    }
    for (long k = 0; k < months; ++k) {
        if (pannotia_step_month(g_w) != PANNOTIA_OK) return die("month step");
        say("month stepped");
    }
    if (save) {
        if (pannotia_save(g_w, save) != PANNOTIA_OK) return die("cannot save");
        say("saved");
    }
    if (out) {
        size_t count = (size_t)nx * (size_t)ny;
        float* buf = (float*)malloc(count * sizeof(float));
        FILE* f = fopen(out, "wb");
        if (!buf || !f) return die("cannot write the output");
        const char magic[8] = {'P', 'N', 'F', 'I', 'E', 'L', 'D', '1'};
        int32_t n32x = nx, n32y = ny, nf = 0;
        fwrite(magic, 1, 8, f);
        fwrite(&n32x, 4, 1, f);
        fwrite(&n32y, 4, 1, f);
        fwrite(&cell_m, 8, 1, f);
        long count_at = ftell(f);
        fwrite(&nf, 4, 1, f);
        int written = 0;
        for (int g = 0; g < pannotia_group_count(); ++g) {
            for (int l = 0; l < pannotia_layer_count(g); ++l) {
                const char* name = pannotia_layer_name(g, l);
                if (pannotia_layer_flags(g, l) & PANNOTIA_LAYER_MONTHLY) {
                    size_t kl = strlen(name) - 4;
                    for (int m = 0; m < 12; ++m) {
                        char nm[48];
                        snprintf(nm, sizeof nm, "%.*s_m%02d", (int)kl, name, m);
                        if (layers && !wanted(layers, nm)) continue;
                        if (put_layer(f, nm, buf, count, &written) != 0) return die(nm);
                    }
                } else {
                    if (layers && !wanted(layers, name)) continue;
                    if (put_layer(f, name, buf, count, &written) != 0) return die(name);
                }
            }
        }
        nf = written;
        fseek(f, count_at, SEEK_SET);
        fwrite(&nf, 4, 1, f);
        if (fclose(f) != 0) return die("cannot write the output");
        free(buf);
        printf("%d layers written to %s\n", written, out);
    }
    pannotia_destroy(g_w);
    return 0;
}
