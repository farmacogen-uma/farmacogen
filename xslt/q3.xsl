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
        <title>FarmacoGen | Estadística del servicio</title>
        <style>
          body { font-family: "Segoe UI", Arial, sans-serif; margin: 0; background: #f4f6f9; color: #1f2933; }
          header { background: #0b5394; color: #ffffff; padding: 20px 32px; }
          header h1 { margin: 0; font-size: 24px; }
          header p { margin: 4px 0 0; opacity: 0.85; }
          main { padding: 24px 32px; max-width: 1200px; margin: 0 auto; }
          .tarjetas { display: flex; flex-wrap: wrap; gap: 16px; margin-bottom: 24px; }
          .tarjeta { flex: 1 1 200px; background: #ffffff; border-radius: 8px; padding: 16px 20px; box-shadow: 0 1px 3px rgba(0,0,0,0.12); }
          .tarjeta .cifra { font-size: 30px; font-weight: 600; color: #0b5394; }
          .tarjeta .cifra.alerta { color: #b42318; }
          .tarjeta .texto { font-size: 13px; color: #52606d; }
          section { background: #ffffff; border-radius: 8px; padding: 16px 20px; margin-bottom: 24px; box-shadow: 0 1px 3px rgba(0,0,0,0.12); overflow-x: auto; }
          h2 { font-size: 18px; margin: 0 0 12px; color: #0b5394; }
          table { width: 100%; border-collapse: collapse; font-size: 14px; }
          th { text-align: left; background: #e8eef6; padding: 8px; }
          td { padding: 8px; border-bottom: 1px solid #e4e7eb; vertical-align: middle; }
          td.num, th.num { text-align: right; }
          tr.con-alerta td { background: #fff4f2; }
          .barra { background: #e4e7eb; border-radius: 4px; height: 10px; width: 120px; display: inline-block; vertical-align: middle; }
          .barra span { display: block; height: 10px; border-radius: 4px; background: #b42318; }
          .etiqueta { display: inline-block; background: #fde2df; color: #b42318; border-radius: 10px; padding: 1px 8px; font-size: 12px; margin-right: 4px; }
          .codigo { font-family: Consolas, monospace; font-size: 13px; color: #52606d; }
          footer { font-size: 12px; color: #52606d; padding: 0 32px 24px; max-width: 1200px; margin: 0 auto; }
        </style>
      </head>
      <body>
        <header>
          <h1>Estadística del servicio de farmacia</h1>
          <p>Alertas farmacogenéticas (CPIC) por fármaco, diagnóstico SNOMED CT y servicio hospitalario</p>
        </header>
        <main>
          <!-- Resumen general -->
          <div class="tarjetas">
            <xsl:call-template name="tarjeta">
              <xsl:with-param name="cifra" select="$res/pacientes"/>
              <xsl:with-param name="texto">pacientes</xsl:with-param>
            </xsl:call-template>
            <xsl:call-template name="tarjeta">
              <xsl:with-param name="cifra" select="$res/pacientes_con_alerta"/>
              <xsl:with-param name="texto">pacientes con alguna alerta</xsl:with-param>
              <xsl:with-param name="alerta" select="true()"/>
            </xsl:call-template>
            <xsl:call-template name="tarjeta">
              <xsl:with-param name="cifra" select="concat($res/porcentaje_pacientes_alerta, ' %')"/>
              <xsl:with-param name="texto">de los pacientes con prescripción tiene alguna alerta</xsl:with-param>
              <xsl:with-param name="alerta" select="true()"/>
            </xsl:call-template>
            <xsl:call-template name="tarjeta">
              <xsl:with-param name="cifra" select="concat($res/prescripciones_con_alerta, ' / ', $res/prescripciones)"/>
              <xsl:with-param name="texto">prescripciones con alerta</xsl:with-param>
            </xsl:call-template>
          </div>

          <!-- Desglose por fármaco, ordenado por número de pacientes con alerta -->
          <section>
            <h2>Fármacos que más alertas generan</h2>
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
                    <xsl:call-template name="clase-fila"/>
                    <td>
                      <strong><xsl:value-of select="farmaco"/></strong>
                      <br/>
                      <span class="codigo"><xsl:value-of select="farmaco_ref"/></span>
                    </td>
                    <td class="codigo">
                      <xsl:choose>
                        <xsl:when test="string(atc)"><xsl:value-of select="atc"/></xsl:when>
                        <xsl:otherwise><xsl:text>sin dato</xsl:text></xsl:otherwise>
                      </xsl:choose>
                    </td>
                    <td>
                      <xsl:for-each select="genes_implicados/*">
                        <span class="etiqueta"><xsl:value-of select="."/></span>
                      </xsl:for-each>
                    </td>
                    <td class="num"><xsl:value-of select="prescripciones"/></td>
                    <td class="num"><xsl:value-of select="prescripciones_con_alerta"/></td>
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
          </section>

          <!-- Desglose por diagnóstico que justifica la prescripción -->
          <section>
            <h2>Alertas por diagnóstico (SNOMED CT)</h2>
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
                    <xsl:call-template name="clase-fila"/>
                    <td><xsl:value-of select="diagnostico"/></td>
                    <td class="codigo"><xsl:value-of select="snomed"/></td>
                    <td class="codigo"><xsl:value-of select="cie10"/></td>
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
          </section>

          <!-- Desglose por servicio hospitalario que prescribe -->
          <section>
            <h2>Alertas por servicio prescriptor</h2>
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
                    <xsl:call-template name="clase-fila"/>
                    <td><xsl:value-of select="servicio"/></td>
                    <td class="num"><xsl:value-of select="prescripciones"/></td>
                    <td class="num"><xsl:value-of select="prescripciones_con_alerta"/></td>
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
          </section>
        </main>
        <footer>
          <p>
            <xsl:text>Una prescripción genera alerta cuando el paciente tiene, en un gen que condiciona el fármaco, </xsl:text>
            <xsl:text>un genotipo de prioridad EHR alta (Abnormal/Priority/High Risk) y CPIC publica una recomendación </xsl:text>
            <xsl:text>para su fenotipo. Datos: colecciones pacientes y farmacos de MongoDB (CPIC, HL7 FHIR R4, SNOMED CT y CIE-10).</xsl:text>
          </p>
        </footer>
      </body>
    </html>
  </xsl:template>

  <!-- Tarjeta con una cifra destacada del resumen -->
  <xsl:template name="tarjeta">
    <xsl:param name="cifra"/>
    <xsl:param name="texto"/>
    <xsl:param name="alerta" select="false()"/>
    <div class="tarjeta">
      <div>
        <xsl:attribute name="class">
          <xsl:text>cifra</xsl:text>
          <xsl:if test="$alerta"><xsl:text> alerta</xsl:text></xsl:if>
        </xsl:attribute>
        <xsl:value-of select="$cifra"/>
      </div>
      <div class="texto"><xsl:value-of select="$texto"/></div>
    </div>
  </xsl:template>

  <!-- Resalta las filas que tienen al menos un paciente con alerta -->
  <xsl:template name="clase-fila">
    <xsl:if test="number(pacientes_con_alerta) &gt; 0">
      <xsl:attribute name="class">con-alerta</xsl:attribute>
    </xsl:if>
  </xsl:template>

  <!-- Porcentaje con barra horizontal y número absoluto -->
  <xsl:template name="porcentaje">
    <xsl:param name="valor"/>
    <xsl:param name="n"/>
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
    <xsl:text> </xsl:text>
    <xsl:value-of select="$valor"/>
    <xsl:text> % (</xsl:text>
    <xsl:value-of select="$n"/>
    <xsl:text>)</xsl:text>
  </xsl:template>

</xsl:stylesheet>
