<?xml version="1.0" encoding="UTF-8"?>
<!--
  Vista q3: estadística del servicio de farmacia por fármaco, diagnóstico y servicio.

  Entrada: XML generado a partir del resultado de consultas/q3.txt (un único
  documento con resumen, por_farmaco, por_diagnostico y por_servicio).
  Los elementos de cada lista se recorren con * para no depender del nombre que
  el script de T2 dé a cada elemento repetido.

  Se considera alerta una prescripción de un fármaco con interacción CPIC cuando
  el paciente tiene, en ese gen, un genotipo de prioridad EHR alta
  (Abnormal/Priority/High Risk) y CPIC da una recomendación para su fenotipo.
-->
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">

  <xsl:output method="html" encoding="UTF-8" indent="yes"/>

  <!-- Plantilla principal: casa con la raíz del documento -->
  <xsl:template match="/">
    <xsl:variable name="res" select="//resumen"/>
    <html lang="es">
      <head>
        <meta charset="UTF-8"/>
        <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
        <title>FarmacoGen - Estadística del servicio</title>
        <style>
          * { box-sizing: border-box; }
          body {
            margin: 0;
            padding: 32px 24px 48px;
            background: #f5f6f8;
            color: #111827;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
            font-size: 14px;
            line-height: 1.5;
            font-variant-numeric: tabular-nums;
          }
          .hoja {
            max-width: 1120px;
            margin: 0 auto;
            background: #ffffff;
            border: 1px solid #d8dee6;
            padding: 36px 44px;
          }
          header {
            border-bottom: 2px solid #111827;
            padding-bottom: 20px;
            margin-bottom: 28px;
          }
          .marca {
            font-size: 11px;
            font-weight: 600;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            color: #4b5563;
            margin-bottom: 6px;
          }
          header h1 {
            margin: 0;
            font-size: 24px;
            font-weight: 600;
            letter-spacing: -0.01em;
            color: #111827;
          }
          .subtitulo {
            margin: 6px 0 0;
            font-size: 13.5px;
            color: #4b5563;
          }
          .resumen {
            display: grid;
            grid-template-columns: repeat(4, minmax(150px, 1fr));
            border: 1px solid #e5e7eb;
            margin-bottom: 32px;
          }
          .metrica {
            padding: 16px 20px;
            border-right: 1px solid #e5e7eb;
          }
          .metrica:last-child {
            border-right: none;
          }
          .metrica .cifra {
            font-size: 26px;
            font-weight: 600;
            line-height: 1.2;
            color: #111827;
          }
          .metrica .cifra.riesgo {
            color: #991b1b;
          }
          .metrica .descripcion {
            font-size: 12px;
            color: #6b7280;
            margin-top: 4px;
          }
          section {
            margin-bottom: 34px;
          }
          section:last-of-type {
            margin-bottom: 24px;
          }
          h2 {
            margin: 0 0 12px;
            font-size: 13px;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: #111827;
          }
          .tabla-wrap {
            overflow-x: auto;
          }
          table {
            width: 100%;
            border-collapse: collapse;
            font-size: 13.5px;
          }
          thead th {
            text-align: left;
            font-size: 11px;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #4b5563;
            padding: 9px 12px 9px 0;
            border-top: 1px solid #d1d5db;
            border-bottom: 1px solid #111827;
            white-space: nowrap;
          }
          tbody td {
            padding: 11px 12px 11px 0;
            border-bottom: 1px solid #e5e7eb;
            vertical-align: top;
            color: #111827;
          }
          tbody tr:last-child td {
            border-bottom: 1px solid #d1d5db;
          }
          td.num, th.num {
            text-align: right;
            white-space: nowrap;
          }
          .principal {
            font-weight: 600;
            color: #111827;
          }
          .sub {
            display: block;
            font-size: 12px;
            color: #6b7280;
            margin-top: 2px;
          }
          .mono {
            font-family: Consolas, "Courier New", monospace;
            font-size: 12.5px;
            color: #374151;
          }
          .riesgo-texto {
            color: #991b1b;
            font-weight: 600;
          }
          .barra {
            background: #e5e7eb;
            height: 7px;
            width: 100px;
            display: inline-block;
            vertical-align: middle;
            margin-right: 8px;
          }
          .barra span {
            display: block;
            height: 7px;
            background: #991b1b;
          }
          .pct-texto {
            white-space: nowrap;
          }
          footer {
            margin-top: 28px;
            padding-top: 14px;
            border-top: 1px solid #e5e7eb;
            font-size: 11.5px;
            color: #6b7280;
          }
          @media (max-width: 760px) {
            body { padding: 12px; }
            .hoja { padding: 20px; }
            .resumen { grid-template-columns: repeat(2, 1fr); }
            .metrica { border-bottom: 1px solid #e5e7eb; }
          }
          @media print {
            body { background: #ffffff; padding: 0; }
            .hoja { border: none; padding: 0; max-width: none; }
          }
        </style>
      </head>
      <body>
        <div class="hoja">
          <header>
            <div class="marca">FarmacoGen / Servicio de Farmacia Hospitalaria</div>
            <h1>Estadística del servicio de farmacia</h1>
            <p class="subtitulo">Resumen de alertas CPIC por fármaco, diagnóstico y servicio</p>
          </header>

          <!-- Resumen general -->
          <div class="resumen">
            <xsl:call-template name="metrica">
              <xsl:with-param name="cifra" select="$res/pacientes"/>
              <xsl:with-param name="descripcion">Pacientes con prescripción</xsl:with-param>
            </xsl:call-template>
            <xsl:call-template name="metrica">
              <xsl:with-param name="cifra" select="$res/pacientes_con_alerta"/>
              <xsl:with-param name="descripcion">Pacientes con alguna alerta</xsl:with-param>
              <xsl:with-param name="riesgo" select="number($res/pacientes_con_alerta) &gt; 0"/>
            </xsl:call-template>
            <xsl:call-template name="metrica">
              <xsl:with-param name="cifra" select="concat($res/porcentaje_pacientes_alerta, ' %')"/>
              <xsl:with-param name="descripcion">Porcentaje de pacientes con alerta</xsl:with-param>
              <xsl:with-param name="riesgo" select="number($res/pacientes_con_alerta) &gt; 0"/>
            </xsl:call-template>
            <xsl:call-template name="metrica">
              <xsl:with-param name="cifra" select="concat($res/prescripciones_con_alerta, ' / ', $res/prescripciones)"/>
              <xsl:with-param name="descripcion">Prescripciones con alerta</xsl:with-param>
            </xsl:call-template>
          </div>

          <!-- Desglose por fármaco, ordenado por número de pacientes con alerta -->
          <section>
            <h2>1. Fármacos que más alertas generan</h2>
            <div class="tabla-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Fármaco</th>
                    <th>ATC</th>
                    <th>Genes implicados</th>
                    <th class="num">Prescripciones</th>
                    <th class="num">Con alerta</th>
                    <th class="num">Pacientes</th>
                    <th>Pacientes con alerta</th>
                  </tr>
                </thead>
                <tbody>
                  <xsl:for-each select="//por_farmaco/*">
                    <tr>
                      <td>
                        <span class="principal"><xsl:value-of select="farmaco"/></span>
                        <span class="sub mono"><xsl:value-of select="farmaco_ref"/></span>
                      </td>
                      <td class="mono">
                        <xsl:choose>
                          <xsl:when test="string(atc)"><xsl:value-of select="atc"/></xsl:when>
                          <xsl:otherwise><xsl:text>sin dato</xsl:text></xsl:otherwise>
                        </xsl:choose>
                      </td>
                      <td class="mono">
                        <xsl:for-each select="genes_implicados/*">
                          <xsl:value-of select="."/>
                          <xsl:if test="position() != last()">
                            <xsl:text>, </xsl:text>
                          </xsl:if>
                        </xsl:for-each>
                      </td>
                      <td class="num"><xsl:value-of select="prescripciones"/></td>
                      <td>
                        <xsl:attribute name="class">
                          <xsl:text>num</xsl:text>
                          <xsl:if test="number(prescripciones_con_alerta) &gt; 0"><xsl:text> riesgo-texto</xsl:text></xsl:if>
                        </xsl:attribute>
                        <xsl:value-of select="prescripciones_con_alerta"/>
                      </td>
                      <td class="num"><xsl:value-of select="pacientes"/></td>
                      <td>
                        <xsl:call-template name="porcentaje">
                          <xsl:with-param name="valor" select="porcentaje_pacientes_alerta"/>
                          <xsl:with-param name="n" select="pacientes_con_alerta"/>
                        </xsl:call-template>
                      </td>
                    </tr>
                  </xsl:for-each>
                </tbody>
              </table>
            </div>
          </section>

          <!-- Desglose por diagnóstico que justifica la prescripción -->
          <section>
            <h2>2. Alertas por diagnóstico (SNOMED CT)</h2>
            <div class="tabla-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Diagnóstico</th>
                    <th>SNOMED CT</th>
                    <th>CIE-10</th>
                    <th>Fármacos prescritos</th>
                    <th class="num">Pacientes</th>
                    <th>Pacientes con alerta</th>
                  </tr>
                </thead>
                <tbody>
                  <xsl:for-each select="//por_diagnostico/*">
                    <tr>
                      <td class="principal"><xsl:value-of select="diagnostico"/></td>
                      <td class="mono"><xsl:value-of select="snomed"/></td>
                      <td class="mono"><xsl:value-of select="cie10"/></td>
                      <td>
                        <xsl:for-each select="farmacos/*">
                          <xsl:value-of select="."/>
                          <xsl:if test="position() != last()">
                            <xsl:text>, </xsl:text>
                          </xsl:if>
                        </xsl:for-each>
                      </td>
                      <td class="num"><xsl:value-of select="pacientes"/></td>
                      <td>
                        <xsl:call-template name="porcentaje">
                          <xsl:with-param name="valor" select="porcentaje_pacientes_alerta"/>
                          <xsl:with-param name="n" select="pacientes_con_alerta"/>
                        </xsl:call-template>
                      </td>
                    </tr>
                  </xsl:for-each>
                </tbody>
              </table>
            </div>
          </section>

          <!-- Desglose por servicio hospitalario que prescribe -->
          <section>
            <h2>3. Alertas por servicio prescriptor</h2>
            <div class="tabla-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Servicio</th>
                    <th class="num">Prescripciones</th>
                    <th class="num">Con alerta</th>
                    <th class="num">Pacientes</th>
                    <th>Pacientes con alerta</th>
                  </tr>
                </thead>
                <tbody>
                  <xsl:for-each select="//por_servicio/*">
                    <tr>
                      <td class="principal"><xsl:value-of select="servicio"/></td>
                      <td class="num"><xsl:value-of select="prescripciones"/></td>
                      <td>
                        <xsl:attribute name="class">
                          <xsl:text>num</xsl:text>
                          <xsl:if test="number(prescripciones_con_alerta) &gt; 0"><xsl:text> riesgo-texto</xsl:text></xsl:if>
                        </xsl:attribute>
                        <xsl:value-of select="prescripciones_con_alerta"/>
                      </td>
                      <td class="num"><xsl:value-of select="pacientes"/></td>
                      <td>
                        <xsl:call-template name="porcentaje">
                          <xsl:with-param name="valor" select="porcentaje_pacientes_alerta"/>
                          <xsl:with-param name="n" select="pacientes_con_alerta"/>
                        </xsl:call-template>
                      </td>
                    </tr>
                  </xsl:for-each>
                </tbody>
              </table>
            </div>
          </section>

          <footer>
            <xsl:text>Documento generado mediante XSLT 1.0 a partir de las colecciones pacientes y farmacos de FarmacoGen (HL7 FHIR R4, SNOMED CT, CIE-10 OMS, RxNorm, ATC y CPIC). Se cuenta alerta cuando coinciden un genotipo de prioridad alta y una recomendación CPIC para ese fenotipo.</xsl:text>
          </footer>
        </div>
      </body>
    </html>
  </xsl:template>

  <!-- Métrica destacada de la franja de resumen -->
  <xsl:template name="metrica">
    <xsl:param name="cifra"/>
    <xsl:param name="descripcion"/>
    <xsl:param name="riesgo" select="false()"/>
    <div class="metrica">
      <div>
        <xsl:attribute name="class">
          <xsl:text>cifra</xsl:text>
          <xsl:if test="$riesgo"><xsl:text> riesgo</xsl:text></xsl:if>
        </xsl:attribute>
        <xsl:value-of select="$cifra"/>
      </div>
      <div class="descripcion"><xsl:value-of select="$descripcion"/></div>
    </div>
  </xsl:template>

  <!-- Porcentaje con barra horizontal y número absoluto -->
  <xsl:template name="porcentaje">
    <xsl:param name="valor"/>
    <xsl:param name="n"/>
    <span class="pct-texto">
      <span class="barra">
        <span>
          <xsl:attribute name="style">
            <xsl:text>width: </xsl:text>
            <xsl:choose>
              <xsl:when test="number($valor) &gt; 100">100</xsl:when>
              <xsl:otherwise><xsl:value-of select="number($valor)"/></xsl:otherwise>
            </xsl:choose>
            <xsl:text>%</xsl:text>
          </xsl:attribute>
        </span>
      </span>
      <span>
        <xsl:if test="number($n) &gt; 0">
          <xsl:attribute name="class">riesgo-texto</xsl:attribute>
        </xsl:if>
        <xsl:value-of select="$valor"/>
        <xsl:text> %</xsl:text>
      </span>
      <xsl:text> (</xsl:text>
      <xsl:value-of select="$n"/>
      <xsl:text>)</xsl:text>
    </span>
  </xsl:template>

</xsl:stylesheet>
