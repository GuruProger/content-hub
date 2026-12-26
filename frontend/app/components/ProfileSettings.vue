<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import type { AuthSession, Page, UserPublic, UserUpdateResponse } from "~/types/api";
import { useApi } from "~/composables/useApi";
import { useAuth } from "~/composables/useAuth";
import { errorMessage, isApiError } from "~/utils/api-error";
import { formatDateTime, relativeTime } from "~/utils/format";
import { validateBio, validateEmail, validatePassword, validateUsername } from "~/utils/validation";

const props = defineProps<{
  profile: UserPublic;
}>();

const emit = defineEmits<{
  updated: [];
}>();

const auth = useAuth();
const api = useApi();

const ALLOWED_AVATAR_TYPES = ["image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif"];
const MAX_AVATAR_BYTES = 5 * 1024 * 1024;

// Profile form
const username = ref(props.profile.username);
const bio = ref(props.profile.bio || "");
const avatarFile = ref<File | null>(null);
const avatarPreview = ref<string | null>(null);
const avatarInput = ref<HTMLInputElement | null>(null);
const profileSaving = ref(false);
const profileError = ref("");
const profileSuccess = ref("");
const profileFieldErrors = ref<Record<string, string>>({});

// Email form
const email = ref(auth.user.value?.email || "");
const emailCurrentPassword = ref("");
const emailSaving = ref(false);
const emailError = ref("");
const emailSuccess = ref("");
const emailFieldErrors = ref<Record<string, string>>({});

// Password form
const newPassword = ref("");
const passwordCurrentPassword = ref("");
const passwordSaving = ref(false);
const passwordError = ref("");
const passwordFieldErrors = ref<Record<string, string>>({});

// Delete account
const showDeleteDialog = ref(false);
const deleting = ref(false);
const deleteError = ref("");
const loggingOut = ref(false);

// Active sessions
const sessions = ref<AuthSession[]>([]);
const sessionsLoading = ref(true);
const sessionsError = ref("");
const revokingSessionId = ref<number | null>(null);

const currentEmail = computed(() => auth.user.value?.email || "");
const previewUsername = computed(() => username.value || props.profile.username);
const previewAvatar = computed(() => avatarPreview.value || props.profile.avatar);

function differsFromProfile(source: UserPublic): boolean {
  return username.value !== source.username || bio.value !== (source.bio || "");
}

function syncProfileFields(source: UserPublic = props.profile) {
  username.value = source.username;
  bio.value = source.bio || "";
}

// Only refresh local fields when the profile belongs to another user or the
// user had no unsaved edits relative to the previous profile; otherwise an
// email save reload would wipe local drafts.
watch(
  () => props.profile,
  (next, previous) => {
    if (!previous || next.id !== previous.id || !differsFromProfile(previous)) {
      syncProfileFields(next);
    }
  },
);

onBeforeUnmount(() => {
  if (avatarPreview.value) URL.revokeObjectURL(avatarPreview.value);
});

function fieldErrorsFrom(error: unknown): Record<string, string> {
  if (isApiError(error)) return error.fields || {};
  return {};
}

function resetAvatarSelection(input?: HTMLInputElement | null) {
  if (avatarPreview.value) URL.revokeObjectURL(avatarPreview.value);
  avatarPreview.value = null;
  avatarFile.value = null;
  const target = input ?? avatarInput.value;
  if (target) target.value = "";
}

function onAvatarSelected(event: Event) {
  profileError.value = "";
  profileFieldErrors.value = {};
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0] || null;
  if (!file) {
    resetAvatarSelection(input);
    return;
  }
  if (!ALLOWED_AVATAR_TYPES.includes(file.type.toLowerCase())) {
    profileError.value = "Unsupported image format. Use JPEG, PNG, WEBP or GIF.";
    resetAvatarSelection(input);
    return;
  }
  if (file.size > MAX_AVATAR_BYTES) {
    profileError.value = "Avatar must be 5 MB or smaller.";
    resetAvatarSelection(input);
    return;
  }
  if (avatarPreview.value) URL.revokeObjectURL(avatarPreview.value);
  avatarPreview.value = URL.createObjectURL(file);
  avatarFile.value = file;
}

async function saveProfile() {
  profileError.value = "";
  profileSuccess.value = "";
  profileFieldErrors.value = {};
  const errors: Record<string, string> = {};
  const name = username.value.trim();
  const usernameError = validateUsername(username.value);
  if (usernameError) errors.username = usernameError;
  const bioError = validateBio(bio.value);
  if (bioError) errors.bio = bioError;
  if (Object.keys(errors).length) {
    profileFieldErrors.value = errors;
    profileError.value = "Please fix the highlighted fields.";
    return;
  }

  const form = new FormData();
  let changed = false;
  if (name !== props.profile.username) {
    form.append("username", name);
    changed = true;
  }
  if (bio.value !== (props.profile.bio || "")) {
    form.append("bio", bio.value);
    changed = true;
  }
  if (avatarFile.value) {
    form.append("avatar", avatarFile.value);
    changed = true;
  }
  if (!changed) {
    profileSuccess.value = "Nothing to update.";
    return;
  }

  profileSaving.value = true;
  try {
    const updated = await api.patch<UserUpdateResponse>(`/api/v1/users/${props.profile.id}`, form);
    await auth.fetchMe();
    if (updated && typeof updated.username === "string") {
      username.value = updated.username;
    }
    if (updated && (typeof updated.bio === "string" || updated.bio === null)) {
      bio.value = updated.bio || "";
    }
    resetAvatarSelection();
    profileSuccess.value = "Profile updated.";
    emit("updated");
  } catch (error) {
    profileFieldErrors.value = fieldErrorsFrom(error);
    profileError.value = errorMessage(error);
  } finally {
    profileSaving.value = false;
  }
}

async function saveEmail() {
  emailError.value = "";
  emailSuccess.value = "";
  emailFieldErrors.value = {};
  const value = email.value.trim().toLowerCase();
  const errors: Record<string, string> = {};
  const emailValidation = validateEmail(value);
  if (emailValidation) errors.email = emailValidation;
  if (!emailCurrentPassword.value) {
    errors.current_password = "Current password is required to change email.";
  }
  if (Object.keys(errors).length) {
    emailFieldErrors.value = errors;
    emailError.value = "Please fix the highlighted fields.";
    return;
  }
  const form = new FormData();
  form.append("email", value);
  form.append("current_password", emailCurrentPassword.value);
  emailSaving.value = true;
  try {
    await api.patch<UserUpdateResponse>(`/api/v1/users/${props.profile.id}`, form);
    await auth.fetchMe();
    emailCurrentPassword.value = "";
    emailSuccess.value = "Email updated.";
    emit("updated");
  } catch (error) {
    emailFieldErrors.value = fieldErrorsFrom(error);
    emailError.value = errorMessage(error);
  } finally {
    emailSaving.value = false;
  }
}

async function savePassword() {
  passwordError.value = "";
  passwordFieldErrors.value = {};
  const pass = newPassword.value;
  const errors: Record<string, string> = {};
  const passwordValidation = validatePassword(newPassword.value, {
    requiredMessage: "New password is required.",
  });
  if (passwordValidation) errors.password = passwordValidation;
  if (!passwordCurrentPassword.value) {
    errors.current_password = "Current password is required.";
  }
  if (Object.keys(errors).length) {
    passwordFieldErrors.value = errors;
    passwordError.value = "Please fix the highlighted fields.";
    return;
  }
  const form = new FormData();
  form.append("password", pass);
  form.append("current_password", passwordCurrentPassword.value);
  passwordSaving.value = true;
  try {
    await api.patch<UserUpdateResponse>(`/api/v1/users/${props.profile.id}`, form);
    // The backend revokes every token on password change; sign in again.
    auth.clearSession();
    await navigateTo({ path: "/login", query: { changed: "1" } });
  } catch (error) {
    passwordFieldErrors.value = fieldErrorsFrom(error);
    passwordError.value = errorMessage(error);
  } finally {
    passwordSaving.value = false;
  }
}

async function deleteAccount() {
  deleting.value = true;
  deleteError.value = "";
  try {
    await api.del(`/api/v1/users/${props.profile.id}`);
    auth.clearSession();
    showDeleteDialog.value = false;
    await navigateTo("/");
  } catch (error) {
    deleteError.value = errorMessage(error);
  } finally {
    deleting.value = false;
  }
}

async function logout() {
  loggingOut.value = true;
  try {
    await auth.logout();
    await navigateTo("/");
  } finally {
    loggingOut.value = false;
  }
}

function sessionLabel(session: AuthSession): string {
  return session.user_agent?.trim() || "Unknown device";
}

async function loadSessions() {
  sessionsLoading.value = true;
  sessionsError.value = "";
  try {
    const response = await api.get<Page<AuthSession>>("/jwt/sessions/", {
      query: { limit: 50 },
    });
    sessions.value = response.items;
  } catch (error) {
    sessionsError.value = errorMessage(error);
  } finally {
    sessionsLoading.value = false;
  }
}

async function revokeSession(session: AuthSession) {
  revokingSessionId.value = session.id;
  sessionsError.value = "";
  try {
    await api.del(`/jwt/sessions/${session.id}`);
    if (session.is_current) {
      auth.clearSession();
      await navigateTo("/login");
      return;
    }
    sessions.value = sessions.value.filter((item) => item.id !== session.id);
  } catch (error) {
    if (isApiError(error) && error.status === 404) {
      sessions.value = sessions.value.filter((item) => item.id !== session.id);
    } else if (isApiError(error) && error.status === 401) {
      auth.clearSession();
      await navigateTo("/login");
    } else {
      sessionsError.value = errorMessage(error);
    }
  } finally {
    revokingSessionId.value = null;
  }
}

onMounted(() => {
  void loadSessions();
});
</script>

<template>
  <section class="settings-panel" aria-labelledby="settings-title">
    <h2 id="settings-title">Account settings</h2>
    <p>Update your public profile, sign-in email and password, or close your account.</p>

    <form class="form-section" novalidate @submit.prevent="saveProfile">
      <h3>Public profile</h3>
      <p>This information is visible on your public profile and on your stories.</p>
      <div v-if="profileError" class="alert alert-error" role="alert">{{ profileError }}</div>
      <div v-if="profileSuccess" class="alert alert-success" role="status">{{ profileSuccess }}</div>

      <div class="form-grid">
        <div class="form-field">
          <label class="field-label" for="settings-username">Username</label>
          <PrimeInputText
            id="settings-username"
            v-model="username"
            autocomplete="username"
            :invalid="Boolean(profileFieldErrors.username)"
          />
          <span class="field-hint">2–50 characters: letters, digits, dot, dash, underscore.</span>
          <span v-if="profileFieldErrors.username" class="field-error">
            {{ profileFieldErrors.username }}
          </span>
        </div>
        <div class="form-field">
          <label class="field-label" for="settings-avatar">Avatar</label>
          <div class="avatar-upload-preview">
            <AvatarBadge :username="previewUsername" :avatar="previewAvatar" :size="58" />
            <div>
              <input
                id="settings-avatar"
                ref="avatarInput"
                class="file-input"
                type="file"
                accept="image/jpeg,image/png,image/webp,image/gif"
                aria-describedby="settings-avatar-hint"
                @change="onAvatarSelected"
              />
              <div id="settings-avatar-hint" class="field-hint">JPEG, PNG, WEBP or GIF · up to 5 MB.</div>
            </div>
          </div>
          <span v-if="profileFieldErrors.avatar" class="field-error">
            {{ profileFieldErrors.avatar }}
          </span>
        </div>
        <div class="form-field span-2">
          <label class="field-label" for="settings-bio">Bio</label>
          <PrimeTextarea
            id="settings-bio"
            v-model="bio"
            rows="4"
            maxlength="1000"
            placeholder="A short note about what you write and build."
            :invalid="Boolean(profileFieldErrors.bio)"
          />
          <span class="field-hint">{{ bio.length }} / 1000 characters.</span>
          <span v-if="profileFieldErrors.bio" class="field-error">{{ profileFieldErrors.bio }}</span>
        </div>
      </div>
      <div class="form-actions">
        <PrimeButton type="submit" label="Save profile" :loading="profileSaving" />
      </div>
    </form>

    <form class="form-section" novalidate @submit.prevent="saveEmail">
      <h3>Email address</h3>
      <p>
        Current email: <strong>{{ currentEmail || "—" }}</strong>. Changing it requires your current password.
      </p>
      <div v-if="emailError" class="alert alert-error" role="alert">{{ emailError }}</div>
      <div v-if="emailSuccess" class="alert alert-success" role="status">{{ emailSuccess }}</div>
      <div class="form-grid">
        <div class="form-field">
          <label class="field-label" for="settings-email">New email</label>
          <PrimeInputText
            id="settings-email"
            v-model="email"
            type="email"
            autocomplete="email"
            :invalid="Boolean(emailFieldErrors.email)"
          />
          <span v-if="emailFieldErrors.email" class="field-error">{{ emailFieldErrors.email }}</span>
        </div>
        <div class="form-field">
          <label class="field-label" for="settings-email-password">Current password</label>
          <PrimePassword
            v-model="emailCurrentPassword"
            input-id="settings-email-password"
            :feedback="false"
            toggle-mask
            autocomplete="current-password"
            :invalid="Boolean(emailFieldErrors.current_password)"
          />
          <span v-if="emailFieldErrors.current_password" class="field-error">
            {{ emailFieldErrors.current_password }}
          </span>
        </div>
      </div>
      <div class="form-actions">
        <PrimeButton type="submit" label="Update email" :loading="emailSaving" />
      </div>
    </form>

    <form class="form-section" novalidate @submit.prevent="savePassword">
      <h3>Password</h3>
      <p>Changing your password signs you out everywhere. You will need to sign in again.</p>
      <div v-if="passwordError" class="alert alert-error" role="alert">{{ passwordError }}</div>
      <div class="form-grid">
        <div class="form-field">
          <label class="field-label" for="settings-new-password">New password</label>
          <PrimePassword
            v-model="newPassword"
            input-id="settings-new-password"
            :feedback="false"
            toggle-mask
            autocomplete="new-password"
            :invalid="Boolean(passwordFieldErrors.password)"
          />
          <span class="field-hint">8–30 characters, up to 72 bytes in UTF-8.</span>
          <span v-if="passwordFieldErrors.password" class="field-error">
            {{ passwordFieldErrors.password }}
          </span>
        </div>
        <div class="form-field">
          <label class="field-label" for="settings-password-current">Current password</label>
          <PrimePassword
            v-model="passwordCurrentPassword"
            input-id="settings-password-current"
            :feedback="false"
            toggle-mask
            autocomplete="current-password"
            :invalid="Boolean(passwordFieldErrors.current_password)"
          />
          <span v-if="passwordFieldErrors.current_password" class="field-error">
            {{ passwordFieldErrors.current_password }}
          </span>
        </div>
      </div>
      <div class="form-actions">
        <PrimeButton type="submit" label="Change password" :loading="passwordSaving" />
      </div>
    </form>

    <div class="form-section" aria-labelledby="settings-sessions-title">
      <h3 id="settings-sessions-title">Active sessions</h3>
      <p>Devices currently signed in to your account. Revoking a session signs that device out immediately.</p>
      <div v-if="sessionsError" class="alert alert-error" role="alert">{{ sessionsError }}</div>
      <p v-if="sessionsLoading" class="field-hint">Loading sessions…</p>
      <p v-else-if="!sessions.length" class="field-hint">No active sessions.</p>
      <ul v-else class="sessions-list">
        <li v-for="session in sessions" :key="session.id" class="session-row">
          <div class="session-meta">
            <strong>{{ sessionLabel(session) }}</strong>
            <span v-if="session.is_current" class="session-current">This device</span>
            <span class="field-hint">
              Last used {{ relativeTime(session.last_used_at) }} · Expires {{ formatDateTime(session.expires_at) }}
            </span>
          </div>
          <PrimeButton
            :label="session.is_current ? 'Sign out this device' : 'Revoke session'"
            class="btn-ghost"
            :loading="revokingSessionId === session.id"
            :disabled="revokingSessionId !== null && revokingSessionId !== session.id"
            @click="revokeSession(session)"
          />
        </li>
      </ul>
    </div>

    <div class="form-section">
      <h3>Session</h3>
      <p>Sign out of Content Hub and revoke all of your tokens.</p>
      <PrimeButton label="Log out" class="btn-ghost" :loading="loggingOut" @click="logout" />
    </div>

    <div class="danger-zone">
      <h3>Delete account</h3>
      <p>Your account will be anonymized and you will be signed out immediately. This cannot be undone.</p>
      <PrimeButton label="Delete account" class="btn-danger" @click="showDeleteDialog = true" />
    </div>

    <PrimeDialog v-model:visible="showDeleteDialog" modal header="Delete your account?">
      <p>
        Your profile will be anonymized, your published stories will stay attributed to a deleted user, and you will
        lose access immediately. This cannot be undone.
      </p>
      <div v-if="deleteError" class="alert alert-error" role="alert">{{ deleteError }}</div>
      <div class="form-actions">
        <PrimeButton label="Yes, delete my account" class="btn-danger" :loading="deleting" @click="deleteAccount" />
        <PrimeButton label="Cancel" class="btn-ghost" :disabled="deleting" @click="showDeleteDialog = false" />
      </div>
    </PrimeDialog>
  </section>
</template>
