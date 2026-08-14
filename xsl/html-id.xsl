<?xml version="1.0" encoding="UTF-8" ?>
<xsl:stylesheet xmlns:xsl="http://www.w3.org/1999/XSL/Transform"
                xmlns:exsl="http://exslt.org/common"
                extension-element-prefixes="exsl"
                version="1.0">

  <xsl:import href="html.xsl" />

  <xsl:variable name="locales"
                select="document('localizations/localizations.xml')/localizations/locale" />
  <xsl:variable name="locale-files"
                select="document('localizations/localizations.xml')/localizations/filename" />
  <xsl:variable name="localizations" select="document($locale-files)" />

  <!-- PreTeXt 2.39 hard-codes these reader controls in English instead of
       routing them through the localization catalog.  Keep the overrides
       here so every regenerated Indonesian reader has a fully Indonesian UI. -->

  <xsl:template name="index-redirect-page">
    <xsl:if test="$chunk-level = ''">
      <xsl:message>PTX:BUG     the $chunk-level variable has been left undefined</xsl:message>
    </xsl:if>
    <xsl:variable name="sanitized-ref">
      <xsl:choose>
        <xsl:when test="$html-index-page-entered-ref = ''"/>
        <xsl:otherwise>
          <xsl:variable name="is-intermediate">
            <xsl:apply-templates select="id($html-index-page-entered-ref)" mode="is-intermediate"/>
          </xsl:variable>
          <xsl:variable name="is-chunk">
            <xsl:apply-templates select="id($html-index-page-entered-ref)" mode="is-chunk"/>
          </xsl:variable>
          <xsl:choose>
            <xsl:when test="($is-intermediate = 'true') or ($is-chunk = 'true')">
              <xsl:value-of select="$html-index-page-entered-ref"/>
            </xsl:when>
            <xsl:otherwise>
              <xsl:message>PTX:WARNING: the requested HTML index page is not a complete page at the current chunking level; defaults will be used</xsl:message>
            </xsl:otherwise>
          </xsl:choose>
        </xsl:otherwise>
      </xsl:choose>
    </xsl:variable>
    <xsl:variable name="html-index-page">
      <xsl:choose>
        <xsl:when test="not($sanitized-ref = '')">
          <xsl:apply-templates select="id($sanitized-ref)" mode="containing-filename"/>
        </xsl:when>
        <xsl:when test="$document-root/frontmatter and ($chunk-level &gt; 0)">
          <xsl:apply-templates select="$document-root/frontmatter" mode="containing-filename"/>
        </xsl:when>
        <xsl:otherwise>
          <xsl:apply-templates select="$document-root" mode="containing-filename"/>
        </xsl:otherwise>
      </xsl:choose>
    </xsl:variable>
    <exsl:document href="index.html" method="html" indent="yes"
                   encoding="UTF-8" doctype-system="about:legacy-compat">
      <html lang="id-ID" dir="ltr">
        <xsl:text>&#xa;</xsl:text>
        <xsl:call-template name="converter-blurb-html"/>
        <head>
          <meta http-equiv="refresh" content="0; URL='{$html-index-page}'" />
          <xsl:call-template name="open-graph-info"/>
        </head>
        <body/>
      </html>
    </exsl:document>
  </xsl:template>

  <xsl:template match="image|interactive[@platform]" mode="description">
    <xsl:if test="description">
      <details class="image-description" aria-live="polite">
        <summary title="Rincian">
          <xsl:call-template name="insert-symbol">
            <xsl:with-param name="name" select="'info'"/>
          </xsl:call-template>
        </summary>
        <div>
          <xsl:attribute name="id">
            <xsl:apply-templates select="." mode="describedby-id"/>
          </xsl:attribute>
          <xsl:apply-templates select="description"/>
        </div>
      </details>
    </xsl:if>
  </xsl:template>

  <xsl:template name="diagacess-instructions">
    <details class="instructions diagcess__instructions">
      <summary>Kontrol papan ketik untuk menjelajahi diagram</summary>
      <div class="diagcess-navigation-controls">
        <table>
          <thead>
            <tr><th>Tombol</th><th>Tindakan</th></tr>
          </thead>
          <tbody>
            <tr><td>Enter, A</td><td>Aktifkan penjelajahan dengan papan ketik</td></tr>
            <tr><td>B</td><td>Aktifkan penjelajahan dengan menu</td></tr>
            <tr><td>Escape</td><td>Keluar dari mode penjelajahan</td></tr>
            <tr><td>Panah bawah</td><td>Jelajahi tingkat berikutnya di bawah</td></tr>
            <tr><td>Panah atas</td><td>Jelajahi tingkat berikutnya di atas</td></tr>
            <tr><td>Panah kanan</td><td>Jelajahi elemen berikutnya pada tingkat ini</td></tr>
            <tr><td>Panah kiri</td><td>Jelajahi elemen sebelumnya pada tingkat ini</td></tr>
            <tr><td>X</td><td>Aktifkan atau nonaktifkan mode ahli</td></tr>
            <tr><td>W</td><td>Tampilkan rincian tambahan jika tersedia</td></tr>
            <tr><td>Spasi</td><td>Ulangi keluaran suara</td></tr>
            <tr><td>M</td><td>Aktifkan pembesaran bertahap</td></tr>
            <tr><td>Koma</td><td>Aktifkan pembesaran langsung</td></tr>
            <tr><td>N</td><td>Nonaktifkan pembesaran</td></tr>
            <tr><td>Z</td><td>Tampilkan atau sembunyikan subtitel</td></tr>
            <tr><td>C</td><td>Gilir pengaturan kontras</td></tr>
            <tr><td>T</td><td>Gunakan warna monokrom</td></tr>
            <tr><td>L</td><td>Ganti bahasa jika tersedia</td></tr>
            <tr><td>K</td><td>Hentikan suara saat ini</td></tr>
            <tr><td>Y</td><td>Hentikan keluaran suara</td></tr>
            <tr><td>O</td><td>Mulai atau hentikan sonifikasi</td></tr>
            <tr><td>P</td><td>Ulangi keluaran sonifikasi</td></tr>
          </tbody>
        </table>
      </div>
    </details>
  </xsl:template>

  <xsl:template name="light-dark-button">
    <button id="light-dark-button" class="light-dark-button button" title="Mode Gelap">
      <xsl:call-template name="insert-symbol">
        <xsl:with-param name="name" select="'dark_mode'"/>
      </xsl:call-template>
      <span class="name">Mode Gelap</span>
    </button>
  </xsl:template>

  <xsl:template name="native-search-box">
    <xsl:if test="$has-native-search">
      <div class="searchbox">
        <div class="searchwidget">
          <button id="searchbutton" class="searchbutton button" type="button"
                  title="Cari di buku">
            <xsl:call-template name="insert-symbol">
              <xsl:with-param name="name" select="'search'"/>
            </xsl:call-template>
            <span class="name">Cari di Buku</span>
          </button>
        </div>
        <xsl:call-template name="native-search-results"/>
      </div>
    </xsl:if>
  </xsl:template>

  <xsl:template name="native-search-results">
    <xsl:if test="$has-native-search">
      <div id="searchresultsplaceholder" class="searchresultsplaceholder" style="display: none">
        <div class="search-results-controls">
          <input aria-label="Istilah pencarian" id="ptxsearch" class="ptxsearch"
                 type="text" name="terms" placeholder="Istilah pencarian"/>
          <button title="Tutup pencarian" aria-label="Tutup pencarian"
                  id="closesearchresults" class="closesearchresults">
            <span class="material-symbols-outlined" aria-hidden="true">close</span>
          </button>
        </div>
        <h2 class="search-results-heading">
          <xsl:apply-templates select="." mode="type-name">
            <xsl:with-param name="string-id" select="'search-results-heading'"/>
          </xsl:apply-templates>
          <xsl:text>: </xsl:text>
        </h2>
        <div id="searchempty" class="searchempty">
          <span>
            <xsl:apply-templates select="." mode="type-name">
              <xsl:with-param name="string-id" select="'no-search-results'"/>
            </xsl:apply-templates>
            <xsl:text>.</xsl:text>
          </span>
        </div>
        <ol id="searchresults" class="searchresults"/>
      </div>
    </xsl:if>
  </xsl:template>

  <!-- PreTeXt 2.39 emits A through Z jump links even when the localized index has no
       entry for a letter.  Bind the navigation to the exact nonempty groups
       in this frozen Indonesian edition so every reader-facing fragment
       target exists. -->
  <xsl:template match="*" mode="index-jump-nav">
    <div class="indexnav">
      <span class="mininav">
        <xsl:apply-templates select="." mode="type-name">
          <xsl:with-param name="string-id" select="'jump-to'"/>
        </xsl:apply-templates>
      </span>
      <span class="indexjump">
        <a href="#indexletter-b">B </a>
        <a href="#indexletter-d">D </a>
        <a href="#indexletter-e">E </a>
        <a href="#indexletter-f">F </a>
        <a href="#indexletter-g">G </a>
        <a href="#indexletter-h">H </a>
        <a href="#indexletter-i">I </a>
        <a href="#indexletter-k">K </a>
        <a href="#indexletter-l">L </a>
        <a href="#indexletter-m">M </a>
        <br/>
        <a href="#indexletter-n">N </a>
        <a href="#indexletter-o">O </a>
        <a href="#indexletter-p">P </a>
        <a href="#indexletter-r">R </a>
        <a href="#indexletter-s">S </a>
        <a href="#indexletter-t">T </a>
        <a href="#indexletter-v">V </a>
      </span>
    </div>
  </xsl:template>

  <xsl:template name="brand-logo">
    <xsl:if test="$docinfo/brandlogo">
      <xsl:variable name="location">
        <xsl:value-of select="$external-directory"/>
        <xsl:value-of select="$docinfo/brandlogo/@source"/>
      </xsl:variable>
      <xsl:choose>
        <xsl:when test="$docinfo/brandlogo/@url">
          <a id="logo-link" class="logo-link" target="_blank">
            <xsl:attribute name="href">
              <xsl:value-of select="$docinfo/brandlogo/@url"/>
            </xsl:attribute>
            <img src="{$location}" alt="Logo Memahami Aljabar Linear"/>
          </a>
        </xsl:when>
        <xsl:otherwise>
          <img src="{$location}" alt="Logo Memahami Aljabar Linear"/>
        </xsl:otherwise>
      </xsl:choose>
    </xsl:if>
  </xsl:template>

  <xsl:template name="extra-js-footer">
    <xsl:if test="not($html.js.extra = '')">
      <script src="{$html.js.extra}"/>
    </xsl:if>
    <script><![CDATA[
document.addEventListener("DOMContentLoaded", function () {
  document.querySelectorAll(".top-button").forEach(function (button) {
    button.title = "Ke atas";
    var name = button.querySelector(".name");
    if (name) name.textContent = "Ke atas";
  });

  var modeButton = document.getElementById("light-dark-button");
  function localizeModeButton() {
    if (!modeButton) return;
    var dark = document.documentElement.classList.contains("dark-mode");
    var label = dark ? "Mode Terang" : "Mode Gelap";
    modeButton.title = label;
    var name = modeButton.querySelector(".name");
    if (name) name.textContent = label;
  }
  localizeModeButton();
  window.setTimeout(localizeModeButton, 0);
  if (modeButton) {
    modeButton.addEventListener("click", function () {
      window.setTimeout(localizeModeButton, 0);
    });
  }
});
    ]]></script>
  </xsl:template>

</xsl:stylesheet>
