#pragma once
#include <stdbool.h>
#include <stdint.h>
#include "esp_err.h"
#include "alert_state.h"
#include "settings.h"

/* TLS client (certificate bundle), LWT "offline" on
 * air_alert/kyiv/device/<id>/status, subscribes to s->mqtt_topic (QoS 1)
 * and feeds alert_state_parse/apply. */
esp_err_t mqtt_start(const settings_t *s);

/* Call in STA mode before Wi-Fi starts: from now on the device counts as
 * "broker lost" until the first connection (offline LED even if Wi-Fi never
 * comes up). Not called in setup-AP mode. */
void mqtt_expect(void);

/* Call from the clock's on_sync: applies a retained message that arrived
 * before the time was known, so its staleness can be judged. */
void mqtt_on_time_sync(void);

/* Receipt for a state message from the broker: retained JSON on
 * air_alert/kyiv/device/<id>/ack, QoS 1, non-blocking (queued in the outbox):
 * {"state":"RED","ts":<ts from the message>,"action":"...","track":N,"at":<device time>}.
 * action: "sound" (track N started or queued), "silent", "stale" (too old, no
 * siren), "same" (state unchanged), "pending" (held until SNTP sync; a final
 * ack follows). m == NULL: unparsable payload, {"action":"invalid","at":...}. */
void mqtt_ack(const alert_msg_t *m, const char *action, int track);

bool mqtt_is_connected(void);

/* 0 while connected; otherwise uptime seconds when the connection was lost
 * (or when the client started, if it never connected). */
int64_t mqtt_disconnected_since(void);
