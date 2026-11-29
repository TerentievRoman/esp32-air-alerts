#pragma once
#include <stdbool.h>
#include <stddef.h>

/* In-place URL decode: '+' -> space, %XX -> byte; malformed escapes kept as-is. */
void admin_urldecode(char *s);

/* Find key in an x-www-form-urlencoded body and decode its value into out.
 * Returns 1 if found, 0 if absent, -1 if the decoded value does not fit
 * (out is then an empty string). */
int admin_form_field(const char *body, const char *key, char *out, size_t len);

/* Check an "Authorization: Basic ..." header value against user:pass. */
bool admin_basic_auth_ok(const char *header, const char *user, const char *pass);

/* Validate the Wi-Fi form fields "ssid" and "wpass" from a POST body.
 * SSID must be 1..32 bytes; password empty or 8..63 bytes. An empty password
 * with the same SSID as old_ssid keeps old_pass; with a different SSID it
 * means an open network (pass = ""). On success fills ssid/pass and returns
 * true; otherwise returns false and sets *err to a user-facing message. */
bool admin_wifi_form(const char *body, const char *old_ssid, const char *old_pass,
                     char ssid[33], char pass[65], const char **err);
