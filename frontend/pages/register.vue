<script setup lang="ts">
import { errorMessage, isApiError } from "~/utils/api-error";
import { safeRedirectPath } from "~/utils/format";

useHead({ title: "Create an account — Content Hub" });

const auth = useAuth();
const route = useRoute();

const username = ref("");
const email = ref("");
const password = ref("");
const submitting = ref(false);
const formError = ref("");
const fieldErrors = ref<Record<string, string>>({});

const redirectTarget = computed(() => safeRedirectPath(route.query.redirect, "/"));
const loginTarget = computed(() => ({
  path: "/login",
  query: route.query.redirect ? { redirect: route.query.redirect } : {},
}));

function validate(): boolean {
  const errors: Record<string, string> = {};
  const name = username.value.trim();
  if (!name) {
    errors.username = "Username is required.";
  } else if (!/^[A-Za-z0-9_.-]+$/.test(name) || name.length < 2 || name.length > 50) {
    errors.username = "Use 2–50 characters: letters, digits, dot, dash or underscore.";
  } else if (name.toLowerCase() === "dev" || name.toLowerCase().startsWith("deleted_")) {
    errors.username = "This username is reserved.";
  }

  const mail = email.value.trim();
  if (!mail) {
    errors.email = "Email is required.";
  } else if (mail.length > 50 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(mail)) {
    errors.email = "Enter a valid email address (max 50 characters).";
  }

  const pass = password.value;
  if (!pass) {
    errors.password = "Password is required.";
  } else if (pass.length < 8 || pass.length > 30) {
    errors.password = "Password must be 8–30 characters.";
  } else if (new TextEncoder().encode(pass).length > 72) {
    errors.password = "Password must be at most 72 bytes in UTF-8.";
  }

  fieldErrors.value = errors;
  if (Object.keys(errors).length) {
    formError.value = "Please fix the highlighted fields.";
    return false;
  }
  return true;
}

async function submit() {
  formError.value = "";
  if (!validate()) return;
  submitting.value = true;
  try {
    await auth.register(username.value, email.value, password.value);
    await navigateTo(redirectTarget.value);
  } catch (error) {
    if (isApiError(error)) {
      fieldErrors.value = error.fields || {};
      formError.value = error.message;
    } else {
      formError.value = errorMessage(error);
    }
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <main class="wrap">
    <div class="auth-wrap">
      <section class="auth-aside">
        <p class="kicker">Join the journal</p>
        <h1>Write, comment, and keep your own desk.</h1>
        <p>
          A Content Hub account gives you a public profile, private drafts, comments and likes —
          and a place to publish essays when you are ready.
        </p>
      </section>

      <section class="auth-card">
        <h2>Create an account</h2>
        <p>All fields are required. Usernames are stored in lowercase.</p>

        <div v-if="formError" class="alert alert-error" role="alert">{{ formError }}</div>

        <form novalidate @submit.prevent="submit">
          <div class="form-field">
            <label class="field-label" for="register-username">Username</label>
            <PrimeInputText
              id="register-username"
              v-model="username"
              autocomplete="username"
              placeholder="maria_volkova"
              :invalid="Boolean(fieldErrors.username)"
            />
            <span class="field-hint">2–50 characters: letters, digits, dot, dash, underscore.</span>
            <span v-if="fieldErrors.username" class="field-error">{{ fieldErrors.username }}</span>
          </div>
          <div class="form-field">
            <label class="field-label" for="register-email">Email</label>
            <PrimeInputText
              id="register-email"
              v-model="email"
              type="email"
              autocomplete="email"
              placeholder="you@example.com"
              :invalid="Boolean(fieldErrors.email)"
            />
            <span v-if="fieldErrors.email" class="field-error">{{ fieldErrors.email }}</span>
          </div>
          <div class="form-field">
            <label class="field-label" for="register-password">Password</label>
            <PrimePassword
              v-model="password"
              input-id="register-password"
              :feedback="false"
              toggle-mask
              autocomplete="new-password"
              placeholder="At least 8 characters"
              :invalid="Boolean(fieldErrors.password)"
            />
            <span class="field-hint">8–30 characters, up to 72 bytes in UTF-8.</span>
            <span v-if="fieldErrors.password" class="field-error">{{ fieldErrors.password }}</span>
          </div>
          <div class="form-actions">
            <PrimeButton type="submit" label="Create account" :loading="submitting" />
          </div>
        </form>

        <p class="auth-switch">
          Already have an account? <NuxtLink :to="loginTarget">Sign in</NuxtLink>
        </p>
      </section>
    </div>
  </main>
</template>
