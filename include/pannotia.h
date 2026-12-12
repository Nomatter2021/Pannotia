/* pannotia.h: the C interface of Pannotia, the world engine. The one header shipped with the shared library
 * (libpannotia); it includes nothing of the engine.
 * Copyright 2026 the authors of Pannotia. SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 (the file LICENSE).
 *
 * A world is opened from a world file (one of the sample worlds), stepped by years and months, and read layer by layer:
 *
 *     pannotia_world* w = NULL;
 *     pannotia_create(&w);
 *     if (pannotia_open(w, "worlds/w1-500.pnw") != PANNOTIA_OK) puts(pannotia_last_error(w));
 *     pannotia_step_year(w);
 *     int nx, ny; double cell_m;
 *     pannotia_size(w, &nx, &ny, &cell_m);
 *     float* t = malloc(sizeof(float) * nx * ny);
 *     pannotia_get_layer(w, "t_mean", t, (size_t)nx * ny);     values in row order: cell (x, y) at y * nx + x
 *     pannotia_destroy(w);
 *
 * Every function returns a status: PANNOTIA_OK (0), PANNOTIA_NOT_YET (1: the layer needs a stepped year), PANNOTIA_ERROR
 * (-1: pannotia_last_error says why), PANNOTIA_BAD_ARGUMENT (-2). The library prints nothing of its own; the engine's
 * contract checks may write to standard error when an invariant breaks.
 * One world is used by one thread at a time; different worlds are independent.
 * Seven groups: terrain, water, vegetation, ice, climate, energy, geology (pannotia_group_*, pannotia_layer_*). The
 * 12-month layers are in climate; their names end in _m00 .. _m11 (month 0 starts at the summer solstice). The current
 * month (pannotia_time) says which of them a drawing should show.
 */
#ifndef PANNOTIA_H
#define PANNOTIA_H

#include <stddef.h>
#include <stdint.h>

#if defined(_WIN32)
#if defined(PANNOTIA_BUILDING)
#define PANNOTIA_API __declspec(dllexport)
#else
#define PANNOTIA_API __declspec(dllimport)
#endif
#else
#define PANNOTIA_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

#define PANNOTIA_API_VERSION 2   /* 2: the energy layers are named energy_* */

enum { PANNOTIA_OK = 0, PANNOTIA_NOT_YET = 1, PANNOTIA_ERROR = -1, PANNOTIA_BAD_ARGUMENT = -2 };
enum { PANNOTIA_LAYER_MONTHLY = 1, PANNOTIA_LAYER_AFTER_STEP = 2 };

typedef struct pannotia_world pannotia_world;

PANNOTIA_API int pannotia_api_version(void);
PANNOTIA_API int pannotia_worldgen_version(void);

PANNOTIA_API int pannotia_create(pannotia_world** out);
PANNOTIA_API void pannotia_destroy(pannotia_world* w);
/* the message of the last call that failed on this world ("" if none) */
PANNOTIA_API const char* pannotia_last_error(const pannotia_world* w);

PANNOTIA_API int pannotia_open(pannotia_world* w, const char* world_file);
/* go on from a state saved by pannotia_save, made from the same world file */
PANNOTIA_API int pannotia_open_saved(pannotia_world* w, const char* world_file, const char* saved);
PANNOTIA_API int pannotia_save(pannotia_world* w, const char* path);

/* a year computes everything; a month moves through the 12 months of the year last stepped (after month 11: next year) */
PANNOTIA_API int pannotia_step_year(pannotia_world* w);
PANNOTIA_API int pannotia_step_month(pannotia_world* w);

PANNOTIA_API int pannotia_size(const pannotia_world* w, int* nx, int* ny, double* cell_m);
/* years stepped since the world file; month 0..11 of the year last stepped, -1 before the first step */
PANNOTIA_API int pannotia_time(const pannotia_world* w, int64_t* year, int* month);
PANNOTIA_API int pannotia_hash(const pannotia_world* w, uint64_t* hash);

PANNOTIA_API int pannotia_group_count(void);
PANNOTIA_API const char* pannotia_group_name(int group);
PANNOTIA_API const char* pannotia_group_about(int group);
PANNOTIA_API int pannotia_layer_count(int group);
/* a 12-month layer is listed once, with the name "<kind>_mMM"; ask for "<kind>_m00" .. "<kind>_m11" */
PANNOTIA_API const char* pannotia_layer_name(int group, int layer);
PANNOTIA_API const char* pannotia_layer_unit(int group, int layer);
PANNOTIA_API int pannotia_layer_flags(int group, int layer);

/* out: count floats, count = nx * ny */
PANNOTIA_API int pannotia_get_layer(pannotia_world* w, const char* name, float* out, size_t count);

#ifdef __cplusplus
}
#endif

#endif /* PANNOTIA_H */
