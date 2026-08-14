<?xml version="1.0" encoding="UTF-8" ?>
<xsl:stylesheet xmlns:xsl="http://www.w3.org/1999/XSL/Transform" version="1.0">

  <xsl:import href="latex.xsl" />

  <xsl:variable name="locales"
                select="document('localizations/localizations.xml')/localizations/locale" />
  <xsl:variable name="locale-files"
                select="document('localizations/localizations.xml')/localizations/filename" />
  <xsl:variable name="localizations" select="document($locale-files)" />

</xsl:stylesheet>
