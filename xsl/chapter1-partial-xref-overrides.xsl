<?xml version="1.0" encoding="UTF-8" ?>
<xsl:stylesheet xmlns:xsl="http://www.w3.org/1999/XSL/Transform" version="1.0">

  <!--
    Build-only treatment for the three forward references whose targets are
    intentionally absent from the bounded Chapter 1 reader.  The canonical
    Indonesian source XML retains its original xref elements.  The complete
    41-unit edition will use the ordinary xref templates and restore links.
  -->
  <xsl:template match="xref[@ref = 'app-sage-reference']" priority="10">
    <xsl:value-of select="normalize-space(.)" />
    <xsl:text> dalam edisi lengkap</xsl:text>
  </xsl:template>

  <xsl:template match="xref[@ref = 'subsec-google']" priority="10">
    <xsl:text>bagian tentang algoritme PageRank Google dalam edisi lengkap</xsl:text>
  </xsl:template>

</xsl:stylesheet>

