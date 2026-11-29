#include "minitest.h"
#include "admin_form.h"

#include <string.h>

TEST(urldecode_plus_and_percent) {
    char s[] = "a+b%20c%23d%2Fe";
    admin_urldecode(s);
    ASSERT_EQ_STR(s, "a b c#d/e");
}
TEST(urldecode_utf8) {
    char s[] = "%D0%9A%D0%B8%D1%97%D0%B2";
    admin_urldecode(s);
    ASSERT_EQ_STR(s, "Київ");
}
TEST(urldecode_bad_escape_kept) {
    char s[] = "100%zz%4";
    admin_urldecode(s);
    ASSERT_EQ_STR(s, "100%zz%4");
}
TEST(field_found_and_decoded) {
    char out[32];
    ASSERT_EQ_INT(admin_form_field("ssid=my+net&wpass=qwerty12%23", "wpass", out, sizeof out), 1);
    ASSERT_EQ_STR(out, "qwerty12#");
    ASSERT_EQ_INT(admin_form_field("ssid=my+net&wpass=x", "ssid", out, sizeof out), 1);
    ASSERT_EQ_STR(out, "my net");
}
TEST(field_prefix_not_confused) {
    char out[32];
    /* "pass" must not match "wpass" */
    ASSERT_EQ_INT(admin_form_field("wpass=secret", "pass", out, sizeof out), 0);
}
TEST(field_missing) {
    char out[8] = "x";
    ASSERT_EQ_INT(admin_form_field("a=1&b=2", "c", out, sizeof out), 0);
}
TEST(field_empty_value) {
    char out[8] = "x";
    ASSERT_EQ_INT(admin_form_field("a=&b=2", "a", out, sizeof out), 1);
    ASSERT_EQ_STR(out, "");
}
TEST(field_too_long_rejected) {
    char out[4];
    ASSERT_EQ_INT(admin_form_field("a=abcdef", "a", out, sizeof out), -1);
}
TEST(field_fits_after_decoding) {
    /* 9 encoded bytes, 3 decoded: must fit a 4-byte buffer */
    char out[4];
    ASSERT_EQ_INT(admin_form_field("a=%41%42%43", "a", out, sizeof out), 1);
    ASSERT_EQ_STR(out, "ABC");
}
TEST(field_cyrillic_fits_exactly) {
    char out[5]; /* "Ки" = 4 bytes UTF-8 + NUL */
    ASSERT_EQ_INT(admin_form_field("a=%D0%9A%D0%B8", "a", out, sizeof out), 1);
    ASSERT_EQ_STR(out, "Ки");
}
TEST(basic_auth_ok) {
    /* admin:admin */
    ASSERT_TRUE(admin_basic_auth_ok("Basic YWRtaW46YWRtaW4=", "admin", "admin"));
}
TEST(basic_auth_wrong_pass) {
    ASSERT_TRUE(!admin_basic_auth_ok("Basic YWRtaW46YWRtaW4=", "admin", "other"));
}
TEST(basic_auth_missing_or_garbage) {
    ASSERT_TRUE(!admin_basic_auth_ok(NULL, "admin", "admin"));
    ASSERT_TRUE(!admin_basic_auth_ok("Bearer abc", "admin", "admin"));
    ASSERT_TRUE(!admin_basic_auth_ok("Basic", "admin", "admin"));
}
TEST(basic_auth_utf8_password) {
    /* admin:пароль1 */
    ASSERT_TRUE(admin_basic_auth_ok("Basic YWRtaW460L/QsNGA0L7Qu9GMMQ==", "admin", "пароль1"));
}

TEST(wifi_form_same_ssid_empty_pass_keeps_old) {
    char ssid[33], pass[65]; const char *err = NULL;
    ASSERT_TRUE(admin_wifi_form("ssid=Home&wpass=", "Home", "oldsecret1", ssid, pass, &err));
    ASSERT_EQ_STR(ssid, "Home");
    ASSERT_EQ_STR(pass, "oldsecret1");
}
TEST(wifi_form_new_ssid_empty_pass_is_open) {
    char ssid[33], pass[65]; const char *err = NULL;
    ASSERT_TRUE(admin_wifi_form("ssid=Cafe&wpass=", "Home", "oldsecret1", ssid, pass, &err));
    ASSERT_EQ_STR(ssid, "Cafe");
    ASSERT_EQ_STR(pass, "");
}
TEST(wifi_form_new_pass_replaces_old) {
    char ssid[33], pass[65]; const char *err = NULL;
    ASSERT_TRUE(admin_wifi_form("ssid=Home&wpass=newsecret2", "Home", "oldsecret1", ssid, pass, &err));
    ASSERT_EQ_STR(pass, "newsecret2");
}
TEST(wifi_form_short_pass_rejected) {
    char ssid[33], pass[65]; const char *err = NULL;
    ASSERT_TRUE(!admin_wifi_form("ssid=Home&wpass=1234567", "Home", "", ssid, pass, &err));
    ASSERT_TRUE(err != NULL && err[0] != '\0');
}
TEST(wifi_form_long_pass_rejected) {
    char ssid[33], pass[65]; const char *err = NULL;
    char body[128] = "ssid=Home&wpass=";
    memset(body + strlen(body), 'a', 64);   /* 64 chars */
    ASSERT_TRUE(!admin_wifi_form(body, "Home", "", ssid, pass, &err));
    ASSERT_TRUE(err != NULL && err[0] != '\0');
}
TEST(wifi_form_max_pass_accepted) {
    char ssid[33], pass[65]; const char *err = NULL;
    char body[128] = "ssid=Home&wpass=";
    memset(body + strlen(body), 'b', 63);   /* 63 chars */
    ASSERT_TRUE(admin_wifi_form(body, "Other", "", ssid, pass, &err));
    ASSERT_EQ_INT((int)strlen(pass), 63);
}
TEST(wifi_form_empty_ssid_rejected) {
    char ssid[33], pass[65]; const char *err = NULL;
    ASSERT_TRUE(!admin_wifi_form("ssid=&wpass=12345678", "Home", "", ssid, pass, &err));
    ASSERT_TRUE(err != NULL && err[0] != '\0');
    err = NULL;
    ASSERT_TRUE(!admin_wifi_form("wpass=12345678", "Home", "", ssid, pass, &err));
    ASSERT_TRUE(err != NULL && err[0] != '\0');
}
TEST(wifi_form_long_ssid_rejected) {
    char ssid[33], pass[65]; const char *err = NULL;
    char body[128] = "ssid=";
    memset(body + strlen(body), 's', 33);   /* 33 bytes */
    strcat(body, "&wpass=");
    ASSERT_TRUE(!admin_wifi_form(body, "Home", "", ssid, pass, &err));
    ASSERT_TRUE(err != NULL && err[0] != '\0');
}
TEST(wifi_form_max_ssid_accepted) {
    char ssid[33], pass[65]; const char *err = NULL;
    char body[128] = "ssid=";
    memset(body + strlen(body), 's', 32);   /* 32 bytes */
    strcat(body, "&wpass=");
    ASSERT_TRUE(admin_wifi_form(body, "Home", "", ssid, pass, &err));
    ASSERT_EQ_INT((int)strlen(ssid), 32);
}
TEST(wifi_form_url_decoding) {
    char ssid[33], pass[65]; const char *err = NULL;
    ASSERT_TRUE(admin_wifi_form("ssid=My+Net%20%D0%9A&wpass=DNZ_197_3", "", "", ssid, pass, &err));
    ASSERT_EQ_STR(ssid, "My Net К");
    ASSERT_EQ_STR(pass, "DNZ_197_3");
}

/* Fill the stack below the caller with non-zero bytes, so a callee that reads
 * an uninitialised local buffer sees garbage instead of lucky zeros. */
static void __attribute__((noinline)) dirty_stack(void) {
    volatile char junk[4096];
    for (size_t i = 0; i < sizeof junk; i++) junk[i] = 'Z';
}
TEST(wifi_form_missing_pass_same_ssid_keeps_old) {
    char ssid[33], pass[65]; const char *err = NULL;
    dirty_stack();
    ASSERT_TRUE(admin_wifi_form("ssid=Home", "Home", "oldsecret1", ssid, pass, &err));
    ASSERT_EQ_STR(ssid, "Home");
    ASSERT_EQ_STR(pass, "oldsecret1");
}
TEST(wifi_form_missing_pass_new_ssid_is_open) {
    char ssid[33], pass[65]; const char *err = NULL;
    dirty_stack();
    ASSERT_TRUE(admin_wifi_form("ssid=Cafe", "Home", "oldsecret1", ssid, pass, &err));
    ASSERT_EQ_STR(ssid, "Cafe");
    ASSERT_EQ_STR(pass, "");
}
TEST(wifi_form_missing_ssid_rejected) {
    char ssid[33], pass[65]; const char *err = NULL;
    dirty_stack();
    ASSERT_TRUE(!admin_wifi_form("wpass=12345678", "Home", "oldsecret1", ssid, pass, &err));
    ASSERT_EQ_STR(err, "Назва мережі: 1–32 символи");
    err = NULL;
    dirty_stack();
    ASSERT_TRUE(!admin_wifi_form("", "Home", "oldsecret1", ssid, pass, &err));
    ASSERT_EQ_STR(err, "Назва мережі: 1–32 символи");
}

int main(void) {
    RUN(urldecode_plus_and_percent); RUN(urldecode_utf8); RUN(urldecode_bad_escape_kept);
    RUN(field_found_and_decoded); RUN(field_prefix_not_confused); RUN(field_missing);
    RUN(field_empty_value); RUN(field_too_long_rejected); RUN(field_fits_after_decoding); RUN(field_cyrillic_fits_exactly);
    RUN(basic_auth_ok); RUN(basic_auth_wrong_pass); RUN(basic_auth_missing_or_garbage);
    RUN(basic_auth_utf8_password);
    RUN(wifi_form_same_ssid_empty_pass_keeps_old); RUN(wifi_form_new_ssid_empty_pass_is_open);
    RUN(wifi_form_new_pass_replaces_old); RUN(wifi_form_short_pass_rejected);
    RUN(wifi_form_long_pass_rejected); RUN(wifi_form_max_pass_accepted);
    RUN(wifi_form_empty_ssid_rejected); RUN(wifi_form_long_ssid_rejected);
    RUN(wifi_form_max_ssid_accepted); RUN(wifi_form_url_decoding);
    RUN(wifi_form_missing_pass_same_ssid_keeps_old); RUN(wifi_form_missing_pass_new_ssid_is_open);
    RUN(wifi_form_missing_ssid_rejected);
    return MT_RESULT();
}
