#include <curl/curl.h>
#include <spawn.h>
#include <sys/wait.h>
#include <poll.h>

extern char **environ;

static size_t curl_body(char *chunk, size_t size, size_t count, void *arg) {
    DeviceJob *j = arg;
    size_t n = size * count;
    if (n > 65536 - j->n) { j->n = 65537; return 0; }
    memcpy(j->data + j->n, chunk, n);
    j->n += n;
    return n;
}

static int device_http(DeviceJob *j) {
    CURL *curl = curl_easy_init();
    if (!curl) return -5;
    curl_easy_setopt(curl, CURLOPT_URL, j->key);
    curl_easy_setopt(curl, CURLOPT_NOSIGNAL, 1L);
    curl_easy_setopt(curl, CURLOPT_TIMEOUT, 30L);
    curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, curl_body);
    curl_easy_setopt(curl, CURLOPT_WRITEDATA, j);
    struct curl_slist *headers = NULL;
    if (j->op == 10) {
        headers = curl_slist_append(NULL, "Content-Type: text/plain; charset=utf-8");
        curl_easy_setopt(curl, CURLOPT_HTTPHEADER, headers);
        curl_easy_setopt(curl, CURLOPT_POSTFIELDSIZE, (long)j->n);
        if (curl_easy_setopt(curl, CURLOPT_COPYPOSTFIELDS, j->data) != CURLE_OK) {
            curl_slist_free_all(headers);
            curl_easy_cleanup(curl);
            return -5;
        }
    }
    j->n = 0;
    CURLcode rc = curl_easy_perform(curl);
    long status = 0;
    curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, &status);
    curl_easy_cleanup(curl);
    curl_slist_free_all(headers);
    if (j->n > 65536) return -4;
    if (rc == CURLE_URL_MALFORMAT) return -7;
    if (rc != CURLE_OK || status < 100 || status > 599) return -5;
    return (int)status * 100000 + 2 + (int)j->n;
}

static int device_command(DeviceJob *j, char **argv) {
    int input[2] = {-1, -1};
    if (j->op == 11 && pipe(input)) return -1;
    FILE *file = j->op == 12 ? tmpfile() : fopen("/dev/null", "r");
    if (!file) { if (input[0] >= 0) { close(input[0]); close(input[1]); } return -1; }
    if (j->op == 12 && (fwrite(j->data, 1, j->n, file) != j->n || fseek(file, 0, SEEK_SET))) {
        fclose(file);
        return -1;
    }
    posix_spawn_file_actions_t a;
    posix_spawn_file_actions_init(&a);
    posix_spawn_file_actions_adddup2(&a, fileno(file), STDIN_FILENO);
    if (j->op == 11) {
        posix_spawn_file_actions_adddup2(&a, input[1], STDOUT_FILENO);
        posix_spawn_file_actions_addclose(&a, input[0]);
        posix_spawn_file_actions_addclose(&a, input[1]);
    } else posix_spawn_file_actions_addopen(&a, STDOUT_FILENO, "/dev/null", O_WRONLY, 0);
    pid_t child;
    int err = posix_spawnp(&child, argv[0], &a, NULL, argv, environ);
    posix_spawn_file_actions_destroy(&a);
    fclose(file);
    if (input[1] >= 0) close(input[1]);
    if (err) { if (input[0] >= 0) close(input[0]); return err == ENOENT ? -2 : -1; }
    if (j->op == 11) {
        j->n = 0;
        struct pollfd fd = {input[0], POLLIN, 0};
        while (j->n <= 65536) {
            if (poll(&fd, 1, 3000) <= 0) { err = -1; break; }
            ssize_t n = read(input[0], j->data + j->n, 65537 - j->n);
            if (n < 0) { err = -1; break; }
            if (!n) break;
            j->n += n;
        }
        close(input[0]);
        if (j->n > 65536) err = -4;
    }
    int status;
    for (int i = 0; ; ++i) {
        pid_t done = waitpid(child, &status, WNOHANG);
        if (done == child) break;
        if (done < 0 && errno != EINTR) return -1;
        if (err || i == 500) {
            kill(child, SIGKILL);
            while (waitpid(child, &status, 0) < 0 && errno == EINTR) {}
            return err ? err : -1;
        }
        usleep(10000);
    }
    if (err) return err;
    if (!WIFEXITED(status) || WEXITSTATUS(status)) return j->op == 11 ? -3 : -1;
    return j->op == 11 ? 2 + (int)j->n : 1;
}

static int device_platform(DeviceJob *j) {
    if (j->op == 9 || j->op == 10) return device_http(j);
    if (j->op == 13) return device_command(j, (char *[]){"xdg-open", j->key, NULL});
    if (j->op != 11 && j->op != 12) return -2;
    if (getenv("WAYLAND_DISPLAY")) {
        if (j->op == 11) return device_command(j, (char *[]){"wl-paste", "--no-newline", NULL});
        return device_command(j, (char *[]){"wl-copy", NULL});
    }
    if (!getenv("DISPLAY")) return -2;
    return device_command(j, (char *[]){"xclip", "-selection", "clipboard", j->op == 11 ? "-o" : "-i", NULL});
}
