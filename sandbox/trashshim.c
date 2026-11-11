/* FUJION: удаление файлов в песочнице агента — в корзину, а не насовсем (09.10, решение Алексея: «в лайт-контроле надо ловить,
 * в bypass пусть делает что хочет»). LD_PRELOAD-перехват unlink / unlinkat / remove: ловит Python (os.remove, shutil.rmtree), Node,
 * git и любые программы на glibc — то, мимо чего шла обёртка rm (trash_rm.py). Живой случай: prime удалил файл os.remove-ом насовсем.
 *
 * Файл под корнем (FUJION_TRASH_ROOTS — проект, F:\Documents, F:\Pictures, F:\Videos; первый подходящий) переносится в
 * <корень>/.fujion-trash/<время запуска>/<путь от корня>. Мимо корзины (удаляется как обычно): режим bypass (читается на лету из
 * settings.json Диспетчера — переключение в ЦУП действует сразу), вне корней, служебное (.git, node_modules, кэши, .venv, .jobs),
 * временные имена (*.tmp, *.swp, *~, *.lock, *.pid, *.part), пустые файлы, ссылки. Внутри .fujion-trash удалять нельзя (её чистит
 * человек). Не удалось перенести — отказ (EPERM), но не удаление.
 * Не граница безопасности: статически собранные программы и прямые системные вызовы её обходят.
 * Сборка: build_trashshim.sh -> lib/libfujiontrash.so */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static int (*r_unlink)(const char *);
static int (*r_unlinkat)(int, const char *, int);
static int (*r_remove)(const char *);
static char roots[8][PATH_MAX];
static int nroots = -1;
static char stamp[32];
static const char *settings = "/home/phoenix/fujion/dispatcher/settings.json";

static void init(void) {
    if (nroots >= 0) return;
    r_unlink = dlsym(RTLD_NEXT, "unlink");
    r_unlinkat = dlsym(RTLD_NEXT, "unlinkat");
    r_remove = dlsym(RTLD_NEXT, "remove");
    nroots = 0;
    const char *e = getenv("FUJION_TRASH_ROOTS");
    if (e) {
        char buf[8 * PATH_MAX];
        strncpy(buf, e, sizeof buf - 1); buf[sizeof buf - 1] = 0;
        for (char *s = strtok(buf, ":"); s && nroots < 8; s = strtok(NULL, ":")) {
            if (!realpath(s, roots[nroots])) continue;
            nroots++;
        }
    }
    const char *st = getenv("FUJION_TRASH_STAMP");
    if (st && *st) snprintf(stamp, sizeof stamp, "%s", st);
    else { time_t t = time(NULL); strftime(stamp, sizeof stamp, "%Y-%m-%d_%H%M%S", localtime(&t)); }
}

/* bypass — «полный доступ, под ответственность Алексея»: корзины нет. Старый perms:bypass без v:2 — это лайт-контроль */
static int bypass_now(void) {
    const char *alt = getenv("FUJION_SETTINGS");                    /* тесты */
    FILE *f = fopen(alt && *alt ? alt : settings, "r");
    if (!f) return 0;
    char b[512]; size_t n = fread(b, 1, sizeof b - 1, f); fclose(f); b[n] = 0;
    char *p = strstr(b, "\"perms\"");
    if (!p) return 0;
    p = strchr(p + 7, '"');
    return p && !strncmp(p, "\"bypass\"", 8) && strstr(b, "\"v\": 2");
}

static int ends(const char *s, const char *suf) {
    size_t a = strlen(s), b = strlen(suf);
    return a >= b && !strcmp(s + a - b, suf);
}

static int skip_name(const char *path) {
    static const char *dirs[] = {"/.git/", "/node_modules/", "/__pycache__/", "/.pytest_cache/", "/.mypy_cache/", "/.ruff_cache/",
                                 "/.venv/", "/venv/", "/.jobs/", "/.cache/", "/dist/", "/build/", 0};
    for (int i = 0; dirs[i]; i++) if (strstr(path, dirs[i])) return 1;
    const char *b = strrchr(path, '/'); b = b ? b + 1 : path;
    static const char *sufs[] = {".tmp", ".temp", ".swp", ".swx", "~", ".lock", ".pid", ".part", ".crdownload", ".pyc", 0};
    for (int i = 0; sufs[i]; i++) if (ends(b, sufs[i])) return 1;
    return !strncmp(b, ".#", 2) || !strncmp(b, "tmp", 3) || !strncmp(b, ".tmp", 4);
}

/* абсолютный путь: каталог — через realpath, имя — как есть (сама ссылка не разыменовывается) */
static int abs_of(int dirfd, const char *p, char *out) {
    char dir[PATH_MAX], tmp[PATH_MAX];
    const char *slash = strrchr(p, '/');
    const char *base = slash ? slash + 1 : p;
    if (!*base || !strcmp(base, ".") || !strcmp(base, "..")) return -1;
    if (p[0] == '/') snprintf(tmp, sizeof tmp, "%.*s", slash == p ? 1 : (int)(slash - p), p);
    else {
        char start[PATH_MAX];
        if (dirfd == AT_FDCWD) { if (!getcwd(start, sizeof start)) return -1; }
        else { char l[64]; snprintf(l, sizeof l, "/proc/self/fd/%d", dirfd); ssize_t k = readlink(l, start, sizeof start - 1); if (k < 0) return -1; start[k] = 0; }
        if (slash) snprintf(tmp, sizeof tmp, "%s/%.*s", start, (int)(slash - p), p); else snprintf(tmp, sizeof tmp, "%s", start);
    }
    if (!realpath(tmp, dir)) return -1;
    snprintf(out, PATH_MAX, "%s/%s", strcmp(dir, "/") ? dir : "", base);
    return 0;
}

static int mkdirs(const char *d) {
    char b[PATH_MAX]; snprintf(b, sizeof b, "%s", d);
    for (char *p = b + 1; *p; p++) if (*p == '/') { *p = 0; mkdir(b, 0777); *p = '/'; }
    return mkdir(b, 0777) && errno != EEXIST ? -1 : 0;
}

/* -> 1 удаление выполнено переносом, 0 — удалять по-настоящему, -1 — отказ (errno) */
static int to_trash(int dirfd, const char *p) {
    init();
    if (!nroots) return 0;
    char a[PATH_MAX];
    if (abs_of(dirfd, p, a)) return 0;
    struct stat st;
    if (lstat(a, &st) || !S_ISREG(st.st_mode) || st.st_size == 0) return 0;
    for (int i = 0; i < nroots; i++) {
        size_t n = strlen(roots[i]);
        if (strncmp(a, roots[i], n) || a[n] != '/') continue;
        if (strstr(a + n, "/.fujion-trash/")) { errno = EPERM; return -1; }          /* корзину чистит человек */
        if (skip_name(a) || bypass_now()) return 0;
        char dst[PATH_MAX * 2], dd[PATH_MAX * 2];
        snprintf(dst, sizeof dst, "%s/.fujion-trash/%s%s", roots[i], stamp, a + n);
        snprintf(dd, sizeof dd, "%s", dst); *strrchr(dd, '/') = 0;
        if (mkdirs(dd)) { errno = EPERM; return -1; }
        if (!access(dst, F_OK)) {                                                      /* то же имя второй раз — суффикс .1, .2 … */
            size_t L = strlen(dst);
            for (int k = 1; k < 1000; k++) { snprintf(dst + L, sizeof dst - L, ".%d", k); if (access(dst, F_OK)) break; }
        }
        if (rename(a, dst)) { errno = EPERM; return -1; }
        fprintf(stderr, "FUJION: %s -> корзина %s (удаление без человека запрещено; он разберёт)\n", a, dd);
        return 1;
    }
    return 0;
}

int unlink(const char *p) {
    int r = to_trash(AT_FDCWD, p);
    return r == 1 ? 0 : r < 0 ? -1 : r_unlink(p);
}

int unlinkat(int fd, const char *p, int flags) {
    if (flags & AT_REMOVEDIR) { init(); return r_unlinkat(fd, p, flags); }
    int r = to_trash(fd, p);
    return r == 1 ? 0 : r < 0 ? -1 : r_unlinkat(fd, p, flags);
}

int remove(const char *p) {
    init();
    struct stat st;
    if (!lstat(p, &st) && S_ISDIR(st.st_mode)) return r_remove(p);
    int r = to_trash(AT_FDCWD, p);
    return r == 1 ? 0 : r < 0 ? -1 : r_remove(p);
}
