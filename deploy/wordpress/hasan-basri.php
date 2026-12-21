<?php
/**
 * Plugin Name: Hasan Basri Tanıtım
 * Description: Elementor veya WordPress sayfasında [hasan_basri] ile botu tanıtın.
 * Version: 1.3.0
 * Author: merd0id
 * License: MIT
 */
defined('ABSPATH') || exit;

function hb_bot_landing_shortcode() {
    wp_enqueue_script('hb-bot-frame', plugins_url('frame.js', __FILE__), array(), '1.3.0', true);
    return sprintf(
        '<iframe class="hb-bot-frame" title="Hasan Basri komut rehberi" src="%s" style="display:block;width:100%%;height:90vh;border:0"></iframe>',
        esc_url(plugins_url('site/index.html?v=1.3.0', __FILE__))
    );
}
add_shortcode('hasan_basri', 'hb_bot_landing_shortcode');
