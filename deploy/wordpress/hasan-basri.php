<?php
/**
 * Plugin Name: Hasan Basri Tanıtım
 * Description: [hasan_basri] ile tanıtım sayfasını, [hasan_basri_oyun] ile yalnızca oyun salonunu ekleyin.
 * Version: 2.2.0
 * Requires at least: 5.8
 * Requires PHP: 7.4
 * Author: merd0id
 * License: MIT
 */
defined('ABSPATH') || exit;

const HB_BOT_VERSION = '2.2.0';

// Tanıtım sayfasını veya oyun salonunu gösteren çerçeveyi üretir. İki kısa kod da bunu kullanır.
// frame.js dosyasını da ekler, böylece çerçeve içeriğin boyuna uyar.
function hb_bot_frame($title, $args) {
    wp_enqueue_script('hb-bot-frame', plugins_url('frame.js', __FILE__), array(), HB_BOT_VERSION, true);
    $args['v'] = HB_BOT_VERSION;
    return sprintf(
        '<iframe class="hb-bot-frame" title="%s" src="%s" allow="clipboard-write" style="display:block;width:100%%;height:90vh;border:0"></iframe>',
        esc_attr($title),
        esc_url(add_query_arg(array_map('rawurlencode', $args), plugins_url('site/index.html', __FILE__)))
    );
}

// Tema menüsüyle çakışırsa [hasan_basri menu="hayir"] sayfanın kendi menüsünü gizler.
// [hasan_basri] kısa kodunu karşılar. WordPress sayfayı çizerken çağırır.
function hb_bot_landing_shortcode($atts) {
    $atts = shortcode_atts(array('menu' => 'evet'), $atts, 'hasan_basri');
    $hide = in_array(strtolower($atts['menu']), array('hayir', 'hayır', '0'), true);
    return hb_bot_frame('Hasan Basri tanıtım sayfası', $hide ? array('menu' => '0') : array());
}
add_shortcode('hasan_basri', 'hb_bot_landing_shortcode');

// Örnek: [hasan_basri_oyun oyun="blackjack"]. Bilinmeyen oyun adı ruleti açar.
// [hasan_basri_oyun] kısa kodunu karşılar ve yalnızca bilinen oyunları açar. WordPress sayfayı
// çizerken çağırır.
function hb_bot_game_shortcode($atts) {
    $atts = shortcode_atts(array('oyun' => 'rulet'), $atts, 'hasan_basri_oyun');
    $games = array('rulet', 'blackjack', 'poker', 'slot', 'zar', 'yazi-tura', 'cark');
    $game = strtr($atts['oyun'], array('ı' => 'i', 'ç' => 'c', 'Ç' => 'c'));
    $game = in_array(strtolower($game), $games, true) ? strtolower($game) : 'rulet';
    return hb_bot_frame('Hasan Basri oyun salonu', array('gorunum' => 'oyun', 'oyun' => $game));
}
add_shortcode('hasan_basri_oyun', 'hb_bot_game_shortcode');
