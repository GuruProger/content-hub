<script setup lang="ts">
useHead({ title: "About — Content Hub" });
</script>

<template>
  <main id="main-content" tabindex="-1" class="wrap">
    <div class="page-shell">
      <div class="page-head">
        <p class="kicker">About the journal</p>
        <h1>An independent journal of software craft.</h1>
        <p>
          Content Hub publishes engineering notes, interface essays and field reports from people
          who build software for a living.
        </p>
      </div>
      <div class="about-grid">
        <p class="about-lead">
          We believe the most useful writing about software is specific: what broke, what we
          measured, what we changed, and what we would do differently next time.
        </p>
        <div class="about-side">
          <p>
            Every story is published by its author. Drafts stay private until the writer decides
            to ship them. Comments are open on published stories, and likes are a quiet signal —
            not a ranking algorithm.
          </p>
          <p>
            The edition is set on a twelve-column grid in Liberation Sans and JetBrains Mono,
            printed on paper white with a single signal red.
          </p>
        </div>
        <div class="about-facts">
          <div class="about-fact">
            <b>Read</b>
            <span>Stories, filtered by topic</span>
          </div>
          <div class="about-fact">
            <b>Write</b>
            <span>Drafts and published essays</span>
          </div>
          <div class="about-fact">
            <b>Discuss</b>
            <span>Comments and likes on stories</span>
          </div>
        </div>
      </div>
      <div class="form-actions">
        <NuxtLink to="/" class="link-btn">Read the latest <span class="arr">→</span></NuxtLink>
      </div>
    </div>
  </main>
</template>
