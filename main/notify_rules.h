#pragma once
#include <stdbool.h>
#include "alert_state.h"
#include "button.h"

/* Which track a state transition plays (0 = silent).
 * - entering CLEAR from UNKNOWN (boot, first retained message) is silent;
 * - stale RED/YELLOW (retained, older than CONFIG_AA_STALE_ALERT_SEC) is silent. */
int notify_track_for(alert_state_t old_state, alert_state_t new_state, bool stale);

typedef enum {
    BTN_ACTION_NONE,
    BTN_ACTION_STOP,   /* stop the sound, keep the state */
    BTN_ACTION_ALERT,  /* local RED */
    BTN_ACTION_CLEAR,  /* local CLEAR */
} btn_action_t;

/* While a sound plays every BOOT gesture only stops it (holding BOOT to
 * silence a real siren must not become a false all-clear); when silent,
 * double = alert, long = clear, short = nothing. */
btn_action_t notify_button_action(button_id_t ev, bool playing);

/* Tracks: 1 alert, 2 clear, 3 anthem (Mon 09:00), 4 short silence (other
 * days 09:00). May new_track interrupt playing_track? Alert <-> clear
 * interrupt each other; only the alert interrupts tracks 3 and 4; nothing
 * interrupts itself. */
bool notify_can_preempt(int playing_track, int new_track);

typedef enum {
    SOUND_INTERRUPT,  /* stop the playing track, play the new one now */
    SOUND_DEFER,      /* play the new one after the playing track ends */
    SOUND_IGNORE,     /* same track is already playing */
} sound_decision_t;

/* 09:00 track for a weekday (tm_wday: 0 = Sunday): Monday 3, otherwise 4. */
int notify_silence_track(int tm_wday);

sound_decision_t notify_sound_decision(int playing_track, int new_track);
