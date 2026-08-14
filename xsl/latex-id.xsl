<?xml version="1.0" encoding="UTF-8" ?>
<xsl:stylesheet xmlns:xsl="http://www.w3.org/1999/XSL/Transform" version="1.0">

  <xsl:import href="latex.xsl" />

  <xsl:variable name="locales"
                select="document('localizations/localizations.xml')/localizations/locale" />
  <xsl:variable name="locale-files"
                select="document('localizations/localizations.xml')/localizations/filename" />
  <xsl:variable name="localizations" select="document($locale-files)" />

  <!-- Bind the Indonesian release identity into the PDF catalog/metadata. -->
  <xsl:param name="latex.preamble.late">
    <xsl:value-of select="$latex.preamble.late.common" />
    <xsl:value-of select="$latex.preamble.late.main" />
    <xsl:text>\hypersetup{pdflang={id-ID},pdftitle={Memahami Aljabar Linear - Edisi Bahasa Indonesia},pdfauthor={David Austin},pdfsubject={Edisi Bahasa Indonesia independen, versi 2026.08.14.1, DOI 10.5281/zenodo.21935111},pdfkeywords={Bahasa Indonesia, id-ID, aljabar linear, buku teks terbuka, PreTeXt},pdfdisplaydoctitle=true}&#xa;</xsl:text>
  </xsl:param>

</xsl:stylesheet>
