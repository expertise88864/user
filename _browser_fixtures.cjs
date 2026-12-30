/* Browser fixture suite (CI job "Browser fixtures").
 * Every check serves its own documents through context.route on a fixture
 * origin, so the suite needs no Preview deployment, no credentials and sends
 * no request to Vercel. It runs on the runner itself; the Preview browser job
 * keeps only the checks that need the exact-SHA deployment.
 */
const fs = require('node:fs');

const FIXTURES = [
  '_test_analytics_origin_browser.cjs',
  '_test_nav_search_browser.cjs',
  '_test_search_focus_browser.cjs',
  '_test_article_prefetch_browser.cjs',
  '_test_settings_public_browser.cjs',
  '_test_admin_editing_browser.cjs',
  '_test_file_groups_browser.cjs',
  '_test_exam_editor_browser.cjs',
  '_test_exam_reading_browser.cjs',
  '_test_exam_toc_browser.cjs',
  '_test_exam_concepts_browser.cjs',
  '_test_settings_panel_browser.cjs',
  '_test_dictionary_undo_browser.cjs',
  '_test_font_loader_browser.cjs',
  '_test_diagram_loading_browser.cjs',
  '_test_diagram_viewer_browser.cjs',
  '_test_article_diagrams_browser.cjs',
  '_test_phone_diagrams_browser.cjs',
  '_test_reading_meta_browser.cjs',
  '_test_reading_engagement_browser.cjs',
  '_test_recovery_pages_browser.cjs',
  '_test_reference_pages_browser.cjs',
  '_test_reading_navigation_browser.cjs',
  '_test_reader_controls_browser.cjs',
  '_test_dark_palette_browser.cjs',
  '_test_phone_reading_browser.cjs',
  '_test_article_folds_browser.cjs',
  '_test_design_browser.cjs',
  '_test_layout_steps_browser.cjs',
  '_test_opening_work_browser.cjs',
  '_test_phone_width_browser.cjs',
  '_test_topic_results_browser.cjs',
  '_test_patient_journeys_browser.cjs',
  '_test_en_locale_browser.cjs',
  '_test_en_runtime_browser.cjs',
  '_test_hans_browser.cjs',
  '_test_draft_media_browser.cjs',
  '_test_editor_drafts_browser.cjs',
  '_test_editor_version_browser.cjs',
  '_test_calculators_browser.cjs',
  '_test_article_publication_browser.cjs',
  '_test_generated_approval_browser.cjs',
  '_test_word_editor_browser.cjs',
  '_test_word_security_browser.cjs',
  '_test_word_admin_browser.cjs',
  '_test_word_ime_browser.cjs',
  '_test_hover_stability_browser.cjs',
  '_test_cmuh_browser.cjs',
];

function options(name) {
  if (name === '_test_reader_controls_browser.cjs') {
    return { readingSource: fs.readFileSync('blog/blog-article-reading.min.js', 'utf8') };
  }
  return undefined;
}

async function runFixtures(browser) {
  // Every suite runs, also after a failure: one CI run then names everything that needs a fix.
  const failed = [];
  for (const name of FIXTURES) {
    try {
      await require('./' + name)(browser, options(name));
    } catch (error) {
      // Name the suite: bare assertions (false !== true) do not say where they failed. The stack is
      // fixed when the error is created, so a message completed later is printed as well.
      console.error('FAILED ' + name + ': ' + error.message);
      if (error.stack) console.error(error.stack);
      failed.push(name);
    }
  }
  if (failed.length) throw new Error(failed.length + ' of ' + FIXTURES.length + ' suites failed: ' + failed.join(', '));
  return FIXTURES.length;
}

module.exports = { FIXTURES, runFixtures };

if (require.main === module) (async () => {
  const { chromium } = require('playwright');
  const browser = await chromium.launch();
  try {
    console.log('Browser fixtures passed: ' + await runFixtures(browser) + ' suites');
  } finally { await browser.close(); }
})().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
