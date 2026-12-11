#define _POSIX_C_SOURCE 200809L

#include <ctype.h>
#include <curl/curl.h>
#include <json-c/json.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define popen _popen
#define pclose _pclose
#endif

struct response_buffer {
    char *data;
    size_t length;
};

static size_t receive_body(char *data, size_t size, size_t count, void *context)
{
    struct response_buffer *buffer = context;
    size_t received = size * count;
    char *grown;

    if (size != 0 && received / size != count) {
        return 0;
    }
    if (received > SIZE_MAX - buffer->length - 1) {
        return 0;
    }
    grown = realloc(buffer->data, buffer->length + received + 1);
    if (grown == NULL) {
        return 0;
    }
    buffer->data = grown;
    memcpy(buffer->data + buffer->length, data, received);
    buffer->length += received;
    buffer->data[buffer->length] = '\0';
    return received;
}

static char *request(const char *base_url, const char *method, const char *path,
                     const char *body, long *status)
{
    CURL *curl = curl_easy_init();
    struct response_buffer response = {0};
    struct curl_slist *headers = NULL;
    char error[CURL_ERROR_SIZE] = {0};
    char *url;
    size_t base_length = strlen(base_url);
    size_t path_length = strlen(path);
    CURLcode result;

    while (base_length > 0 && base_url[base_length - 1] == '/') {
        base_length--;
    }
    url = malloc(base_length + path_length + 1);
    response.data = malloc(1);
    if (curl == NULL || url == NULL || response.data == NULL) {
        fprintf(stderr, "Unable to allocate HTTP request resources.\n");
        if (curl != NULL) {
            curl_easy_cleanup(curl);
        }
        free(url);
        free(response.data);
        return NULL;
    }
    response.data[0] = '\0';
    memcpy(url, base_url, base_length);
    memcpy(url + base_length, path, path_length + 1);

    headers = curl_slist_append(headers, "Accept: application/json");
    if (body != NULL) {
        headers = curl_slist_append(headers, "Content-Type: application/json");
    }
    curl_easy_setopt(curl, CURLOPT_URL, url);
    curl_easy_setopt(curl, CURLOPT_HTTPHEADER, headers);
    curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, receive_body);
    curl_easy_setopt(curl, CURLOPT_WRITEDATA, &response);
    curl_easy_setopt(curl, CURLOPT_ERRORBUFFER, error);
    curl_easy_setopt(curl, CURLOPT_TIMEOUT, 120L);
    curl_easy_setopt(curl, CURLOPT_NOSIGNAL, 1L);
    curl_easy_setopt(curl, CURLOPT_USERAGENT, "dashboard1-prompt-cli/1.0");

    if (strcmp(method, "POST") == 0) {
        curl_easy_setopt(curl, CURLOPT_POST, 1L);
        curl_easy_setopt(curl, CURLOPT_POSTFIELDS, body);
        curl_easy_setopt(curl, CURLOPT_POSTFIELDSIZE, (long)strlen(body));
    } else if (strcmp(method, "DELETE") == 0) {
        curl_easy_setopt(curl, CURLOPT_CUSTOMREQUEST, "DELETE");
    }

    result = curl_easy_perform(curl);
    if (result != CURLE_OK) {
        fprintf(stderr, "HTTP request failed: %s\n",
                error[0] != '\0' ? error : curl_easy_strerror(result));
        free(response.data);
        response.data = NULL;
    } else {
        curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, status);
    }

    curl_slist_free_all(headers);
    curl_easy_cleanup(curl);
    free(url);
    return response.data;
}

static json_object *parse_json(const char *text)
{
    if (text == NULL || *text == '\0') {
        return NULL;
    }
    return json_tokener_parse(text);
}

static const char *string_field(json_object *object, const char *field)
{
    json_object *value;

    if (object != NULL && json_object_object_get_ex(object, field, &value) &&
        json_object_get_type(value) == json_type_string) {
        return json_object_get_string(value);
    }
    return "";
}

static void report_api_error(const char *body, long status)
{
    json_object *response = parse_json(body);
    const char *message = string_field(response, "error");

    if (*message != '\0') {
        fprintf(stderr, "Server error (%ld): %s\n", status, message);
    } else {
        fprintf(stderr, "Server returned HTTP status %ld.\n", status);
    }
    if (response != NULL) {
        json_object_put(response);
    }
}

static int response_ok(const char *body, long status)
{
    if (body == NULL) {
        return 0;
    }
    if (status < 200 || status >= 300) {
        report_api_error(body, status);
        return 0;
    }
    return 1;
}

static char *join_arguments(int argc, char **argv, int start)
{
    size_t length = 1;
    char *joined;

    for (int i = start; i < argc; i++) {
        length += strlen(argv[i]) + (i == start ? 0 : 1);
    }
    joined = malloc(length);
    if (joined == NULL) {
        return NULL;
    }
    joined[0] = '\0';
    for (int i = start; i < argc; i++) {
        if (i != start) {
            strcat(joined, " ");
        }
        strcat(joined, argv[i]);
    }
    return joined;
}

static char *read_line(const char *label)
{
    char *line = NULL;
    size_t capacity = 0;
    ssize_t length;

    fputs(label, stdout);
    fflush(stdout);
    length = getline(&line, &capacity, stdin);
    if (length < 0) {
        free(line);
        return NULL;
    }
    while (length > 0 && (line[length - 1] == '\n' || line[length - 1] == '\r')) {
        line[--length] = '\0';
    }
    return line;
}

static char *trim(char *text)
{
    char *start = text;
    size_t length;

    while (isspace((unsigned char)*start)) {
        start++;
    }
    length = strlen(start);
    while (length > 0 && isspace((unsigned char)start[length - 1])) {
        start[--length] = '\0';
    }
    if (start != text) {
        memmove(text, start, length + 1);
    }
    return text;
}

static char *read_multiline(void)
{
    char *line = NULL;
    size_t capacity = 0;
    size_t length = 0;
    char *content = calloc(1, 1);
    ssize_t line_length;

    if (content == NULL) {
        return NULL;
    }
    puts("Content (finish with a line containing only '.'): ");
    while ((line_length = getline(&line, &capacity, stdin)) >= 0) {
        if ((line_length == 2 && line[0] == '.' && line[1] == '\n') ||
            (line_length == 3 && line[0] == '.' && line[1] == '\r' &&
             line[2] == '\n') ||
            (line_length == 1 && line[0] == '.')) {
            break;
        }
        if ((size_t)line_length > 20000 - length) {
            fprintf(stderr, "Prompt content cannot exceed 20,000 bytes.\n");
            free(content);
            free(line);
            return NULL;
        }
        if ((size_t)line_length > SIZE_MAX - length - 1) {
            free(content);
            free(line);
            return NULL;
        }
        char *grown = realloc(content, length + (size_t)line_length + 1);
        if (grown == NULL) {
            free(content);
            free(line);
            return NULL;
        }
        content = grown;
        memcpy(content + length, line, (size_t)line_length);
        length += (size_t)line_length;
        content[length] = '\0';
    }
    free(line);
    return content;
}

static json_object *prompt_from_input(void)
{
    const char *fields[] = {"title", "description", "category"};
    const char *labels[] = {"Title: ", "Description: ", "Category: "};
    json_object *prompt = json_object_new_object();
    json_object *tags = json_object_new_array();
    char *values[3] = {NULL, NULL, NULL};
    char *tag_line = NULL;
    char *content = NULL;

    if (prompt == NULL || tags == NULL) {
        fprintf(stderr, "Unable to allocate prompt data.\n");
        json_object_put(prompt);
        json_object_put(tags);
        return NULL;
    }
    for (size_t i = 0; i < 3; i++) {
        values[i] = read_line(labels[i]);
        if (values[i] == NULL) {
            fprintf(stderr, "Input ended before the prompt was complete.\n");
            goto fail;
        }
        trim(values[i]);
        json_object_object_add(prompt, fields[i], json_object_new_string(values[i]));
    }
    tag_line = read_line("Tags (comma-separated, or blank): ");
    content = read_multiline();
    if (tag_line == NULL || content == NULL) {
        fprintf(stderr, "Input ended before the prompt was complete.\n");
        goto fail;
    }
    char *save_pointer = NULL;
    for (char *tag = strtok_r(tag_line, ",", &save_pointer); tag != NULL;
         tag = strtok_r(NULL, ",", &save_pointer)) {
        trim(tag);
        if (*tag != '\0') {
            json_object_array_add(tags, json_object_new_string(tag));
        }
    }
    json_object_object_add(prompt, "content", json_object_new_string(content));
    json_object_object_add(prompt, "tags", tags);
    tags = NULL;

    for (size_t i = 0; i < 3; i++) {
        free(values[i]);
    }
    free(tag_line);
    free(content);
    return prompt;

fail:
    for (size_t i = 0; i < 3; i++) {
        free(values[i]);
    }
    free(tag_line);
    free(content);
    json_object_put(tags);
    json_object_put(prompt);
    return NULL;
}

static int save_prompt(const char *base_url, json_object *prompt)
{
    const char *body = json_object_to_json_string_ext(prompt, JSON_C_TO_STRING_PLAIN);
    long status = 0;
    char *response = request(base_url, "POST", "/api/prompts", body, &status);
    json_object *result;
    json_object *saved;
    json_object *id = NULL;

    if (!response_ok(response, status)) {
        free(response);
        return 0;
    }
    result = parse_json(response);
    free(response);
    if (result == NULL || !json_object_object_get_ex(result, "prompt", &saved)) {
        fprintf(stderr, "Server returned an invalid save response.\n");
        json_object_put(result);
        return 0;
    }
    json_object_object_get_ex(saved, "id", &id);
    printf("Saved prompt with ID %lld.\n",
           (long long)(id != NULL ? json_object_get_int64(id) : 0));
    json_object_put(result);
    return 1;
}

static void print_tags(json_object *prompt)
{
    json_object *tags;

    if (!json_object_object_get_ex(prompt, "tags", &tags) ||
        json_object_get_type(tags) != json_type_array ||
        json_object_array_length(tags) == 0) {
        return;
    }
    fputs("Tags: ", stdout);
    for (size_t i = 0; i < json_object_array_length(tags); i++) {
        json_object *tag = json_object_array_get_idx(tags, i);
        printf("%s%s", i == 0 ? "" : ", ", json_object_get_string(tag));
    }
    putchar('\n');
}

static int list_prompts(const char *base_url)
{
    long status = 0;
    char *body = request(base_url, "GET", "/api/prompts", NULL, &status);
    json_object *result;
    json_object *prompts;

    if (!response_ok(body, status)) {
        free(body);
        return 0;
    }
    result = parse_json(body);
    free(body);
    if (result == NULL ||
        !json_object_object_get_ex(result, "prompts", &prompts) ||
        json_object_get_type(prompts) != json_type_array) {
        fprintf(stderr, "Server returned an invalid prompt list.\n");
        json_object_put(result);
        return 0;
    }
    if (json_object_array_length(prompts) == 0) {
        puts("No saved prompts.");
    }
    for (size_t i = 0; i < json_object_array_length(prompts); i++) {
        json_object *prompt = json_object_array_get_idx(prompts, i);
        json_object *id = NULL;
        json_object_object_get_ex(prompt, "id", &id);
        printf("[%lld] %s (%s)\n",
               (long long)(id != NULL ? json_object_get_int64(id) : 0),
               string_field(prompt, "title"), string_field(prompt, "category"));
        printf("    %s\n", string_field(prompt, "description"));
        print_tags(prompt);
    }
    json_object_put(result);
    return 1;
}

static int generate_prompt(const char *base_url, const char *message)
{
    json_object *payload = json_object_new_object();
    json_object *history = json_object_new_array();
    long status = 0;
    char *body;
    json_object *result;
    json_object *prompts;
    const char *response_status;
    int success = 1;

    if (payload == NULL || history == NULL) {
        fprintf(stderr, "Unable to allocate request data.\n");
        json_object_put(payload);
        json_object_put(history);
        return 0;
    }
    json_object_object_add(payload, "message", json_object_new_string(message));
    json_object_object_add(payload, "history", history);
    body = (char *)json_object_to_json_string_ext(payload, JSON_C_TO_STRING_PLAIN);
    char *response = request(base_url, "POST", "/api/generate", body, &status);
    json_object_put(payload);
    if (!response_ok(response, status)) {
        free(response);
        return 0;
    }
    result = parse_json(response);
    free(response);
    if (result == NULL) {
        fprintf(stderr, "Server returned invalid JSON.\n");
        return 0;
    }
    response_status = string_field(result, "status");
    printf("%s\n\n", string_field(result, "message"));

    if (strcmp(response_status, "needs_input") == 0) {
        json_object *questions;
        if (json_object_object_get_ex(result, "questions", &questions) &&
            json_object_get_type(questions) == json_type_array) {
            for (size_t i = 0; i < json_object_array_length(questions); i++) {
                printf("- %s\n",
                       json_object_get_string(json_object_array_get_idx(questions, i)));
            }
        }
        json_object_put(result);
        return 1;
    }

    if (!json_object_object_get_ex(result, "prompts", &prompts) ||
        json_object_get_type(prompts) != json_type_array) {
        fprintf(stderr, "Server returned an invalid prompt response.\n");
        json_object_put(result);
        return 0;
    }
    for (size_t i = 0; i < json_object_array_length(prompts); i++) {
        json_object *prompt = json_object_array_get_idx(prompts, i);
        printf("%zu. %s (%s)\n", i + 1, string_field(prompt, "title"),
               string_field(prompt, "category"));
        printf("%s\n", string_field(prompt, "description"));
        printf("%s\n", string_field(prompt, "content"));
        print_tags(prompt);
        putchar('\n');
    }

    if (json_object_array_length(prompts) > 0) {
        char *answer = read_line("Save a prompt? Enter its number, or 0 to skip: ");
        if (answer != NULL) {
            char *end = NULL;
            long selection = strtol(answer, &end, 10);
            while (end != NULL && isspace((unsigned char)*end)) {
                end++;
            }
            if (end != answer && end != NULL && *end == '\0' && selection > 0 &&
                (size_t)selection <= json_object_array_length(prompts)) {
                success = save_prompt(
                    base_url,
                    json_object_array_get_idx(prompts, (size_t)selection - 1));
            }
            free(answer);
        }
    }
    json_object_put(result);
    return success;
}

static int parse_id(const char *text, long long *id)
{
    char *end = NULL;
    long long value = strtoll(text, &end, 10);

    while (end != NULL && isspace((unsigned char)*end)) {
        end++;
    }
    if (end == text || end == NULL || *end != '\0' || value <= 0) {
        fprintf(stderr, "Prompt ID must be a positive integer.\n");
        return 0;
    }
    *id = value;
    return 1;
}

static int confirm_delete(void)
{
    char *answer = read_line("Delete this prompt? [y/N]: ");
    int confirmed = answer != NULL &&
                    (strcmp(answer, "y") == 0 || strcmp(answer, "Y") == 0);
    free(answer);
    return confirmed;
}

static int delete_prompt(const char *base_url, long long id)
{
    char path[64];
    long status = 0;
    char *response;

    if (snprintf(path, sizeof(path), "/api/prompts/%lld", id) >= (int)sizeof(path)) {
        fprintf(stderr, "Prompt ID is too large.\n");
        return 0;
    }
    if (!confirm_delete()) {
        puts("Delete cancelled.");
        return 1;
    }
    response = request(base_url, "DELETE", path, NULL, &status);
    if (!response_ok(response, status)) {
        free(response);
        return 0;
    }
    free(response);
    puts("Prompt deleted.");
    return 1;
}

static int write_to_program(const char *program, const char *text)
{
    FILE *pipe = popen(program, "w");
    int write_ok;
    int close_status;

    if (pipe == NULL) {
        return 0;
    }
    write_ok = fputs(text, pipe) != EOF;
    close_status = pclose(pipe);
    return write_ok && close_status == 0;
}

static int program_available(const char *program)
{
    char command[128];

    if (snprintf(command, sizeof(command), "command -v %s >/dev/null 2>&1", program) >=
        (int)sizeof(command)) {
        return 0;
    }
    return system(command) == 0;
}

static int copy_to_clipboard(const char *text)
{
#ifdef _WIN32
    return program_available("clip") && write_to_program("clip", text);
#elif defined(__APPLE__)
    return program_available("pbcopy") && write_to_program("pbcopy", text);
#else
    if (getenv("WAYLAND_DISPLAY") != NULL && program_available("wl-copy") &&
        write_to_program("wl-copy", text)) {
        return 1;
    }
    if (getenv("DISPLAY") != NULL && program_available("xclip") &&
        write_to_program("xclip -selection clipboard", text)) {
        return 1;
    }
    return program_available("xsel") &&
           write_to_program("xsel --clipboard --input", text);
#endif
}

static int copy_prompt(const char *base_url, long long id)
{
    long status = 0;
    char *body = request(base_url, "GET", "/api/prompts", NULL, &status);
    json_object *result;
    json_object *prompts;
    json_object *selected = NULL;

    if (!response_ok(body, status)) {
        free(body);
        return 0;
    }
    result = parse_json(body);
    free(body);
    if (result == NULL ||
        !json_object_object_get_ex(result, "prompts", &prompts) ||
        json_object_get_type(prompts) != json_type_array) {
        fprintf(stderr, "Server returned an invalid prompt list.\n");
        json_object_put(result);
        return 0;
    }
    for (size_t i = 0; i < json_object_array_length(prompts); i++) {
        json_object *prompt = json_object_array_get_idx(prompts, i);
        json_object *prompt_id = NULL;
        if (json_object_object_get_ex(prompt, "id", &prompt_id) &&
            json_object_get_int64(prompt_id) == id) {
            selected = prompt;
            break;
        }
    }
    if (selected == NULL) {
        fprintf(stderr, "Prompt %lld was not found.\n", id);
        json_object_put(result);
        return 0;
    }
    const char *content = string_field(selected, "content");
    if (copy_to_clipboard(content)) {
        printf("Copied prompt %lld to the clipboard.\n", id);
    } else {
        fprintf(stderr, "No supported clipboard utility found; printing the prompt:\n");
        puts(content);
    }
    json_object_put(result);
    return 1;
}

static void usage(const char *program)
{
    fprintf(stderr,
            "Usage: %s [--url BASE_URL] <generate|list|save|delete|copy> [arguments]\n"
            "  generate <goal>   Generate prompts and optionally save one\n"
            "  list              List saved prompts\n"
            "  save              Enter and save a prompt\n"
            "  delete <id>       Confirm and delete a saved prompt\n"
            "  copy <id>          Copy a saved prompt to the system clipboard\n"
            "Set PROMPT_API_URL to override the default http://127.0.0.1:5000.\n",
            program);
}

int main(int argc, char **argv)
{
    const char *base_url = getenv("PROMPT_API_URL");
    const char *command;
    int command_index = 1;
    int success = 0;

    if (base_url == NULL || *base_url == '\0') {
        base_url = "http://127.0.0.1:5000";
    }
    if (argc > 2 && strcmp(argv[1], "--url") == 0) {
        base_url = argv[2];
        command_index = 3;
    }
    if (command_index >= argc) {
        usage(argv[0]);
        return 2;
    }
    command = argv[command_index];

    if (curl_global_init(CURL_GLOBAL_DEFAULT) != CURLE_OK) {
        fprintf(stderr, "Unable to initialize libcurl.\n");
        return 1;
    }
#ifndef _WIN32
    signal(SIGPIPE, SIG_IGN);
#endif

    if (strcmp(command, "generate") == 0) {
        char *message = join_arguments(argc, argv, command_index + 1);
        if (message == NULL || *message == '\0') {
            fprintf(stderr, "Provide an idea after 'generate'.\n");
        } else {
            success = generate_prompt(base_url, message);
        }
        free(message);
    } else if (strcmp(command, "list") == 0) {
        success = list_prompts(base_url);
    } else if (strcmp(command, "save") == 0) {
        json_object *prompt = prompt_from_input();
        if (prompt != NULL) {
            success = save_prompt(base_url, prompt);
            json_object_put(prompt);
        }
    } else if (strcmp(command, "delete") == 0 || strcmp(command, "copy") == 0) {
        long long id;
        if (command_index + 1 >= argc || !parse_id(argv[command_index + 1], &id)) {
            if (command_index + 1 >= argc) {
                fprintf(stderr, "Provide a prompt ID.\n");
            }
        } else if (strcmp(command, "delete") == 0) {
            success = delete_prompt(base_url, id);
        } else {
            success = copy_prompt(base_url, id);
        }
    } else {
        usage(argv[0]);
    }

    curl_global_cleanup();
    return success ? 0 : 1;
}
