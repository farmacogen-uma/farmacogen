<?xml version="1.0" encoding="UTF-8"?>
<!--
  Vista q2: ficha farmacogenética individual de un paciente.

  Entrada: XML generado por src/t2/ejecutar_consulta.py a partir de
  consultas/q2.txt (estructura <respuesta><item>...</item></respuesta>).
  Los elementos de cada lista se recorren con * para no depender del nombre
  del elemento repetido.
-->
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">

  <xsl:output method="html" encoding="UTF-8" indent="yes"/>

  <!-- Plantilla principal: casa con la raíz del documento XML -->
  <xsl:template match="/">
    <xsl:variable name="doc" select="/*/*[1]"/>
    <html lang="es">
      <head>
        <meta charset="UTF-8"/>
        <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
        <title>
          <xsl:text>FarmacoGen - Ficha del paciente</xsl:text>
          <xsl:if test="$doc/paciente/id">
            <xsl:text> </xsl:text>
            <xsl:value-of select="$doc/paciente/id"/>
          </xsl:if>
        </title>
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
          .encabezado-superior {
            display: flex;
            justify-content: space-between;
            align-items: baseline;
            flex-wrap: wrap;
            gap: 12px;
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
          .id-paciente {
            font-family: Consolas, "Courier New", monospace;
            font-size: 15px;
            font-weight: 600;
            color: #111827;
            border: 1px solid #cbd5e1;
            padding: 3px 10px;
            background: #f8fafc;
          }
          .ficha-datos {
            display: grid;
            grid-template-columns: repeat(4, minmax(140px, 1fr));
            gap: 16px;
            margin-top: 20px;
            padding-top: 16px;
            border-top: 1px solid #e5e7eb;
          }
          .dato-etiqueta {
            display: block;
            font-size: 11px;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #6b7280;
            margin-bottom: 2px;
          }
          .dato-valor {
            font-size: 14px;
            font-weight: 500;
            color: #111827;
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
          .estado-vacio {
            margin: 0;
            padding: 12px 14px;
            border: 1px solid #e5e7eb;
            background: #fafafa;
            color: #4b5563;
            font-size: 13.5px;
          }
          .presentaciones {
            margin: 0;
            padding-left: 16px;
            font-size: 12.5px;
            color: #374151;
          }
          .presentaciones li {
            margin-bottom: 3px;
          }
          a {
            color: #1e3a5f;
            text-decoration: underline;
            text-underline-offset: 2px;
          }
          a:hover {
            color: #111827;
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
            .ficha-datos, .resumen { grid-template-columns: repeat(2, 1fr); }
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
          <xsl:choose>
            <xsl:when test="$doc/paciente">
              <header>
                <div class="marca">FarmacoGen / Servicio de Farmacia Hospitalaria</div>
                <div class="encabezado-superior">
                  <h1>Ficha farmacogenética del paciente</h1>
                  <span class="id-paciente"><xsl:value-of select="$doc/paciente/id"/></span>
                </div>
                <div class="ficha-datos">
                  <div>
                    <span class="dato-etiqueta">Sexo</span>
                    <span class="dato-valor">
                      <xsl:call-template name="traducir-sexo">
                        <xsl:with-param name="valor" select="$doc/paciente/sexo"/>
                      </xsl:call-template>
                    </span>
                  </div>
                  <div>
                    <span class="dato-etiqueta">Fecha de nacimiento</span>
                    <span class="dato-valor mono"><xsl:value-of select="$doc/paciente/fecha_nacimiento"/></span>
                  </div>
                  <div>
                    <span class="dato-etiqueta">Población de referencia</span>
                    <span class="dato-valor"><xsl:value-of select="$doc/paciente/poblacion"/></span>
                  </div>
                  <div>
                    <span class="dato-etiqueta">Estado del registro</span>
                    <span class="dato-valor">
                      <xsl:choose>
                        <xsl:when test="$doc/paciente/activo = 'true'">Activo</xsl:when>
                        <xsl:otherwise>Inactivo</xsl:otherwise>
                      </xsl:choose>
                    </span>
                  </div>
                </div>
              </header>

              <!-- Resumen cuantitativo -->
              <div class="resumen">
                <xsl:call-template name="metrica">
                  <xsl:with-param name="cifra" select="$doc/resumen/total_alertas_cpic"/>
                  <xsl:with-param name="descripcion">Alertas CPIC detectadas</xsl:with-param>
                  <xsl:with-param name="riesgo" select="number($doc/resumen/total_alertas_cpic) &gt; 0"/>
                </xsl:call-template>
                <xsl:call-template name="metrica">
                  <xsl:with-param name="cifra" select="concat($doc/resumen/genotipos_alto_riesgo, ' / ', $doc/resumen/total_genotipos)"/>
                  <xsl:with-param name="descripcion">Genotipos de prioridad EHR alta</xsl:with-param>
                  <xsl:with-param name="riesgo" select="number($doc/resumen/genotipos_alto_riesgo) &gt; 0"/>
                </xsl:call-template>
                <xsl:call-template name="metrica">
                  <xsl:with-param name="cifra" select="concat($doc/resumen/prescripciones_activas, ' / ', $doc/resumen/total_prescripciones)"/>
                  <xsl:with-param name="descripcion">Prescripciones activas</xsl:with-param>
                </xsl:call-template>
                <xsl:call-template name="metrica">
                  <xsl:with-param name="cifra" select="$doc/resumen/total_condiciones"/>
                  <xsl:with-param name="descripcion">Diagnósticos codificados</xsl:with-param>
                </xsl:call-template>
              </div>

              <!-- Sección 1: alertas farmacogenéticas CPIC -->
              <section>
                <h2>1. Alertas farmacogenéticas CPIC</h2>
                <xsl:choose>
                  <xsl:when test="count($doc/prescripciones/*/alertas_cpic/*) &gt; 0">
                    <div class="tabla-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Fármaco y servicio</th>
                            <th>Gen y fenotipo</th>
                            <th>Evidencia CPIC</th>
                            <th>Implicación y acción recomendada</th>
                            <th>Referencia</th>
                          </tr>
                        </thead>
                        <tbody>
                          <xsl:for-each select="$doc/prescripciones/*">
                            <xsl:variable name="farmaco_nombre" select="nombre_farmaco"/>
                            <xsl:variable name="farmaco_ref" select="farmaco_ref"/>
                            <xsl:variable name="servicio_presc" select="servicio"/>
                            <xsl:variable name="diag_texto" select="diagnostico_asociado/texto"/>
                            <xsl:for-each select="alertas_cpic/*">
                              <tr>
                                <td>
                                  <span class="principal"><xsl:value-of select="$farmaco_nombre"/></span>
                                  <span class="sub mono"><xsl:value-of select="$farmaco_ref"/></span>
                                  <span class="sub">
                                    <xsl:value-of select="$servicio_presc"/>
                                    <xsl:if test="normalize-space($diag_texto) != ''">
                                      <xsl:text> - </xsl:text>
                                      <xsl:value-of select="$diag_texto"/>
                                    </xsl:if>
                                  </span>
                                </td>
                                <td>
                                  <span class="principal">
                                    <xsl:value-of select="simbolo_gen"/>
                                    <xsl:text> </xsl:text>
                                    <xsl:value-of select="diplotipo_paciente"/>
                                  </span>
                                  <span class="sub"><xsl:value-of select="fenotipo_paciente"/></span>
                                  <span class="sub riesgo-texto"><xsl:value-of select="prioridad_ehr"/></span>
                                </td>
                                <td>
                                  <span class="riesgo-texto">
                                    <xsl:text>Nivel </xsl:text>
                                    <xsl:value-of select="nivel_cpic"/>
                                  </span>
                                  <xsl:if test="normalize-space(clasificacion) != ''">
                                    <span class="sub"><xsl:value-of select="clasificacion"/></span>
                                  </xsl:if>
                                  <xsl:if test="normalize-space(poblacion) != ''">
                                    <span class="sub"><xsl:value-of select="poblacion"/></span>
                                  </xsl:if>
                                </td>
                                <td>
                                  <xsl:if test="normalize-space(implicacion) != ''">
                                    <div><xsl:value-of select="implicacion"/></div>
                                  </xsl:if>
                                  <xsl:if test="normalize-space(accion) != ''">
                                    <div style="margin-top: 5px;">
                                      <strong>Recomendación: </strong>
                                      <xsl:value-of select="accion"/>
                                    </div>
                                  </xsl:if>
                                </td>
                                <td>
                                  <xsl:if test="normalize-space(guia_url) != ''">
                                    <a>
                                      <xsl:attribute name="href">
                                        <xsl:value-of select="guia_url"/>
                                      </xsl:attribute>
                                      <xsl:attribute name="target">_blank</xsl:attribute>
                                      <xsl:attribute name="rel">noopener noreferrer</xsl:attribute>
                                      <xsl:choose>
                                        <xsl:when test="normalize-space(guia_nombre) != ''">
                                          <xsl:value-of select="guia_nombre"/>
                                        </xsl:when>
                                        <xsl:otherwise>Guía CPIC</xsl:otherwise>
                                      </xsl:choose>
                                    </a>
                                  </xsl:if>
                                </td>
                              </tr>
                            </xsl:for-each>
                          </xsl:for-each>
                        </tbody>
                      </table>
                    </div>
                  </xsl:when>
                  <xsl:when test="count($doc/prescripciones/*/datos_farmaco/atc_codigo[normalize-space(.) != '']) = 0">
                    <p class="estado-vacio">
                      <xsl:text>Sin recomendaciones cruzadas disponibles todavía: la colección farmacos no contiene aún los documentos enlazados en la base de datos consultada.</xsl:text>
                    </p>
                  </xsl:when>
                  <xsl:otherwise>
                    <p class="estado-vacio">
                      <xsl:text>No se han detectado alertas farmacogenéticas CPIC para las prescripciones registradas de este paciente.</xsl:text>
                    </p>
                  </xsl:otherwise>
                </xsl:choose>
              </section>

              <!-- Sección 2: perfil farmacogenético -->
              <section>
                <h2>2. Perfil farmacogenético</h2>
                <div class="tabla-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Gen</th>
                        <th>Identificadores</th>
                        <th>Diplotipo</th>
                        <th>Fenotipo CPIC</th>
                        <th>Prioridad EHR</th>
                        <th>Fecha</th>
                      </tr>
                    </thead>
                    <tbody>
                      <xsl:for-each select="$doc/genotipos/*">
                        <tr>
                          <td>
                            <span class="principal"><xsl:value-of select="simbolo_gen"/></span>
                            <xsl:if test="normalize-space(nombre_gen) != ''">
                              <span class="sub"><xsl:value-of select="nombre_gen"/></span>
                            </xsl:if>
                          </td>
                          <td>
                            <span class="mono"><xsl:value-of select="gen_ref"/></span>
                            <xsl:if test="normalize-space(cromosoma) != ''">
                              <span class="sub">
                                <xsl:text>Chr </xsl:text>
                                <xsl:value-of select="cromosoma"/>
                              </span>
                            </xsl:if>
                            <xsl:if test="normalize-space(ensembl) != ''">
                              <span class="sub mono"><xsl:value-of select="ensembl"/></span>
                            </xsl:if>
                          </td>
                          <td class="mono principal"><xsl:value-of select="diplotipo"/></td>
                          <td><xsl:value-of select="fenotipo"/></td>
                          <td>
                            <xsl:choose>
                              <xsl:when test="contains(prioridad_ehr, 'High Risk') or contains(prioridad_ehr, 'Abnormal')">
                                <span class="riesgo-texto"><xsl:value-of select="prioridad_ehr"/></span>
                              </xsl:when>
                              <xsl:otherwise>
                                <xsl:value-of select="prioridad_ehr"/>
                              </xsl:otherwise>
                            </xsl:choose>
                          </td>
                          <td class="mono"><xsl:value-of select="fecha_analisis"/></td>
                        </tr>
                      </xsl:for-each>
                    </tbody>
                  </table>
                </div>
              </section>

              <!-- Sección 3: prescripciones y medicamentos -->
              <section>
                <h2>3. Prescripciones activas y medicamentos</h2>
                <div class="tabla-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Principio activo</th>
                        <th>Posología</th>
                        <th>Servicio</th>
                        <th>Diagnóstico asociado</th>
                        <th>Presentaciones CIMA</th>
                        <th>Evaluación CPIC</th>
                      </tr>
                    </thead>
                    <tbody>
                      <xsl:for-each select="$doc/prescripciones/*">
                        <tr>
                          <td>
                            <span class="principal"><xsl:value-of select="nombre_farmaco"/></span>
                            <span class="sub mono"><xsl:value-of select="farmaco_ref"/></span>
                            <xsl:if test="normalize-space(datos_farmaco/atc_codigo) != ''">
                              <span class="sub mono">
                                <xsl:text>ATC </xsl:text>
                                <xsl:value-of select="datos_farmaco/atc_codigo"/>
                              </span>
                            </xsl:if>
                            <xsl:if test="normalize-space(datos_farmaco/drugbank) != ''">
                              <span class="sub mono"><xsl:value-of select="datos_farmaco/drugbank"/></span>
                            </xsl:if>
                            <xsl:if test="normalize-space(datos_farmaco/snomed_vtm) != ''">
                              <span class="sub mono">
                                <xsl:text>VTM </xsl:text>
                                <xsl:value-of select="datos_farmaco/snomed_vtm"/>
                              </span>
                            </xsl:if>
                          </td>
                          <td>
                            <span>
                              <xsl:value-of select="dosis/valor"/>
                              <xsl:text> </xsl:text>
                              <xsl:value-of select="dosis/unidad"/>
                            </span>
                            <span class="sub">
                              <xsl:value-of select="dosis/frecuencia"/>
                              <xsl:text>, vía </xsl:text>
                              <xsl:value-of select="dosis/via"/>
                            </span>
                            <span class="sub">
                              <xsl:text>Estado: </xsl:text>
                              <xsl:value-of select="estado"/>
                            </span>
                          </td>
                          <td>
                            <span><xsl:value-of select="servicio"/></span>
                            <span class="sub mono"><xsl:value-of select="fecha_inicio"/></span>
                          </td>
                          <td>
                            <span><xsl:value-of select="diagnostico_asociado/texto"/></span>
                            <span class="sub mono">
                              <xsl:text>SNOMED </xsl:text>
                              <xsl:value-of select="diagnostico_asociado/codigo_snomed"/>
                            </span>
                          </td>
                          <td>
                            <xsl:choose>
                              <xsl:when test="count(datos_farmaco/presentaciones_muestra/*) &gt; 0">
                                <ul class="presentaciones">
                                  <xsl:for-each select="datos_farmaco/presentaciones_muestra/*">
                                    <li>
                                      <xsl:value-of select="nombre"/>
                                      <xsl:if test="normalize-space(nregistro) != ''">
                                        <xsl:text> (reg. </xsl:text>
                                        <xsl:value-of select="nregistro"/>
                                        <xsl:text>)</xsl:text>
                                      </xsl:if>
                                    </li>
                                  </xsl:for-each>
                                </ul>
                              </xsl:when>
                              <xsl:otherwise>
                                <span class="sub">Sin datos CIMA</span>
                              </xsl:otherwise>
                            </xsl:choose>
                          </td>
                          <td>
                            <xsl:choose>
                              <xsl:when test="count(alertas_cpic/*) &gt; 0">
                                <span class="riesgo-texto">
                                  <xsl:value-of select="count(alertas_cpic/*)"/>
                                  <xsl:choose>
                                    <xsl:when test="count(alertas_cpic/*) = 1"> alerta</xsl:when>
                                    <xsl:otherwise> alertas</xsl:otherwise>
                                  </xsl:choose>
                                </span>
                              </xsl:when>
                              <xsl:when test="normalize-space(datos_farmaco/atc_codigo) != ''">
                                <xsl:text>Sin alerta</xsl:text>
                              </xsl:when>
                              <xsl:otherwise>
                                <span class="sub">Pendiente de farmacos</span>
                              </xsl:otherwise>
                            </xsl:choose>
                          </td>
                        </tr>
                      </xsl:for-each>
                    </tbody>
                  </table>
                </div>
              </section>

              <!-- Sección 4: diagnósticos clínicos -->
              <section>
                <h2>4. Diagnósticos clínicos</h2>
                <div class="tabla-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Diagnóstico</th>
                        <th>SNOMED CT</th>
                        <th>CIE-10 OMS</th>
                        <th>Estado</th>
                        <th>Fecha inicio</th>
                      </tr>
                    </thead>
                    <tbody>
                      <xsl:for-each select="$doc/condiciones/*">
                        <tr>
                          <td class="principal"><xsl:value-of select="texto"/></td>
                          <td>
                            <span class="mono"><xsl:value-of select="snomed_codigo"/></span>
                            <span class="sub"><xsl:value-of select="snomed_termino"/></span>
                          </td>
                          <td>
                            <span class="mono"><xsl:value-of select="cie10_codigo"/></span>
                            <span class="sub"><xsl:value-of select="cie10_termino"/></span>
                          </td>
                          <td><xsl:value-of select="estado"/></td>
                          <td class="mono"><xsl:value-of select="fecha_inicio"/></td>
                        </tr>
                      </xsl:for-each>
                    </tbody>
                  </table>
                </div>
              </section>

              <footer>
                <xsl:text>Documento generado mediante XSLT 1.0 a partir de las colecciones pacientes, farmacogenes y farmacos de FarmacoGen (HL7 FHIR R4, SNOMED CT, CIE-10 OMS, HGNC, RxNorm, ATC, CPIC y CIMA AEMPS).</xsl:text>
              </footer>
            </xsl:when>
            <xsl:otherwise>
              <header>
                <div class="marca">FarmacoGen / Servicio de Farmacia Hospitalaria</div>
                <h1>Ficha farmacogenética del paciente</h1>
              </header>
              <p class="estado-vacio">
                <xsl:text>No se ha encontrado ningún paciente en el documento XML de entrada.</xsl:text>
              </p>
            </xsl:otherwise>
          </xsl:choose>
        </div>
      </body>
    </html>
  </xsl:template>

  <!-- Bloque de métrica del resumen -->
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

  <!-- Traduce el código FHIR administrative-gender al español -->
  <xsl:template name="traducir-sexo">
    <xsl:param name="valor"/>
    <xsl:choose>
      <xsl:when test="$valor = 'female'">Mujer</xsl:when>
      <xsl:when test="$valor = 'male'">Hombre</xsl:when>
      <xsl:when test="$valor = 'other'">Otro</xsl:when>
      <xsl:otherwise><xsl:value-of select="$valor"/></xsl:otherwise>
    </xsl:choose>
  </xsl:template>

</xsl:stylesheet>
