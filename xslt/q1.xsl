<?xml version="1.0" encoding="UTF-8"?>
<!--
  Vista q1: panel de alertas farmacogenéticas del servicio de farmacia.

  Entrada: XML generado por src/t2/ejecutar_consulta.py a partir de
  consultas/q1.txt (estructura <respuesta><item>...</item></respuesta>).
-->
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
  <xsl:output method="html" encoding="UTF-8" indent="yes"/>
  <xsl:param name="modo_prueba" select="'false'"/>
  <xsl:key name="servicios" match="respuesta/item" use="servicio"/>

  <xsl:template match="/">
    <xsl:variable name="filas" select="respuesta/item"/>
    <xsl:variable name="n_alertas" select="count($filas[estado='alerta'])"/>
    <xsl:variable name="n_no_eval" select="count($filas[estado='no_evaluado'])"/>
    <xsl:variable name="n_recom" select="count($filas[estado='con_recomendacion'])"/>
    <html lang="es">
      <head>
        <meta charset="UTF-8"/>
        <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
        <title>FarmacoGen - Panel de alertas</title>
        <style><![CDATA[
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
            max-width: 1260px;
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
          .encabezado-superior {
            display: flex;
            justify-content: space-between;
            align-items: baseline;
            flex-wrap: wrap;
            gap: 12px;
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
          .etiqueta-cabecera {
            font-family: Consolas, "Courier New", monospace;
            font-size: 13px;
            font-weight: 600;
            color: #111827;
            border: 1px solid #cbd5e1;
            padding: 3px 10px;
            background: #f8fafc;
          }
          .demo {
            margin: 12px 0 0;
            padding: 8px 12px;
            border: 1px solid #d97706;
            background: #fffbeb;
            color: #78350f;
            font-size: 12.5px;
            font-weight: 600;
          }
          .resumen {
            display: grid;
            grid-template-columns: repeat(4, minmax(150px, 1fr));
            border: 1px solid #e5e7eb;
            margin-bottom: 24px;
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
          .nota-clinica {
            margin-bottom: 24px;
            padding: 12px 14px;
            border: 1px solid #e5e7eb;
            background: #fafafa;
            color: #4b5563;
            font-size: 13px;
          }
          .nota-clinica strong {
            color: #111827;
          }
          section {
            margin-bottom: 32px;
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
          .panel-filtros {
            padding: 16px 20px;
            border: 1px solid #e5e7eb;
            background: #fafafa;
            margin-bottom: 28px;
          }
          .filtros {
            display: flex;
            flex-wrap: wrap;
            gap: 14px;
            align-items: end;
          }
          .filtros label {
            display: flex;
            flex-direction: column;
            gap: 4px;
            font-size: 11px;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #4b5563;
          }
          input, select, button {
            font-family: inherit;
            font-size: 13.5px;
            border: 1px solid #cbd5e1;
            padding: 7px 10px;
            background: #ffffff;
            color: #111827;
          }
          input { min-width: 260px; }
          button {
            cursor: pointer;
            font-weight: 500;
            background: #f8fafc;
          }
          button:hover {
            background: #eef2f6;
            border-color: #94a3b8;
          }
          :focus-visible {
            outline: 2px solid #111827;
            outline-offset: 2px;
          }
          #contador {
            margin: 12px 0 0;
            font-size: 12.5px;
            color: #4b5563;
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
          .bloque-diagnostico {
            margin: 6px 0 4px;
          }
          .estado {
            display: inline-block;
            font-size: 13px;
            font-weight: 600;
          }
          .estado.alerta {
            color: #991b1b;
          }
          .estado.no_evaluado {
            color: #78350f;
          }
          .estado.con_recomendacion {
            color: #374151;
          }
          .nota-estado {
            margin: 6px 0 0;
            font-size: 12px;
            color: #4b5563;
          }
          .motivos {
            margin: 6px 0 0;
            padding-left: 16px;
            font-size: 12.5px;
            color: #374151;
          }
          .motivos li {
            margin-bottom: 2px;
          }
          details {
            min-width: 300px;
            max-width: 620px;
          }
          summary {
            cursor: pointer;
            color: #111827;
            font-weight: 600;
            font-size: 13px;
            text-decoration: underline;
            text-underline-offset: 2px;
          }
          details h3 {
            margin: 12px 0 6px;
            font-size: 11.5px;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #374151;
          }
          details p {
            margin: 6px 0;
            font-size: 13px;
          }
          details ul {
            margin: 6px 0;
            padding-left: 18px;
            font-size: 12.5px;
            color: #374151;
          }
          .regla {
            padding: 10px 12px;
            margin: 8px 0;
            background: #fafafa;
            border: 1px solid #e5e7eb;
          }
          .regla p {
            margin: 5px 0;
          }
          .texto-cpic {
            white-space: pre-line;
          }
          .muted {
            color: #6b7280;
            font-size: 12px;
          }
          a {
            color: #1e3a5f;
            text-decoration: underline;
            text-underline-offset: 2px;
          }
          a:hover {
            color: #111827;
          }
          .vacio {
            margin: 12px 0 0;
            padding: 14px 16px;
            border: 1px solid #e5e7eb;
            background: #fafafa;
            color: #4b5563;
            font-size: 13.5px;
            text-align: center;
          }
          [hidden] {
            display: none !important;
          }
          footer {
            margin-top: 28px;
            padding-top: 14px;
            border-top: 1px solid #e5e7eb;
            font-size: 11.5px;
            color: #6b7280;
          }
          @media (max-width: 820px) {
            body { padding: 12px; }
            .hoja { padding: 20px; }
            .resumen { grid-template-columns: repeat(2, 1fr); }
            .metrica { border-bottom: 1px solid #e5e7eb; }
            input { min-width: 180px; }
          }
          @media print {
            body { background: #ffffff; padding: 0; }
            .hoja { border: none; padding: 0; max-width: none; }
            .panel-filtros, button { display: none; }
            details { max-width: none; }
          }
        ]]></style>
      </head>
      <body>
        <div class="hoja">
          <header>
            <div class="marca">FarmacoGen / Servicio de Farmacia Hospitalaria</div>
            <div class="encabezado-superior">
              <h1>Panel de alertas del farmacéutico</h1>
              <xsl:if test="$filas">
                <span class="etiqueta-cabecera">
                  <xsl:text>Evaluación: </xsl:text>
                  <xsl:value-of select="$filas[1]/fecha_evaluacion"/>
                </span>
              </xsl:if>
            </div>
            <p class="subtitulo">Prescripciones activas cruzadas con las guías CPIC</p>
            <xsl:if test="$modo_prueba='true'">
              <p class="demo">MUESTRA DE PRUEBA - resultados sintéticos de validación, no ejecución de Atlas</p>
            </xsl:if>
          </header>

          <div class="resumen">
            <div class="metrica">
              <div class="cifra"><xsl:value-of select="count($filas)"/></div>
              <div class="descripcion">Prescripciones revisadas</div>
            </div>
            <div class="metrica">
              <div>
                <xsl:attribute name="class">
                  <xsl:text>cifra</xsl:text>
                  <xsl:if test="$n_alertas &gt; 0"><xsl:text> riesgo</xsl:text></xsl:if>
                </xsl:attribute>
                <xsl:value-of select="$n_alertas"/>
              </div>
              <div class="descripcion">Con alerta</div>
            </div>
            <div class="metrica">
              <div class="cifra"><xsl:value-of select="$n_no_eval"/></div>
              <div class="descripcion">Sin evaluar por completo</div>
            </div>
            <div class="metrica">
              <div class="cifra"><xsl:value-of select="$n_recom"/></div>
              <div class="descripcion">Con recomendación (sin alerta)</div>
            </div>
          </div>

          <div class="nota-clinica">
            <xsl:text>Se marca como alerta toda prescripción cuya recomendación CPIC coincide con un genotipo de prioridad alta en el paciente. Cuando faltan datos (como la puntuación de actividad o el historial del tratamiento), queda pendiente de evaluar.</xsl:text>
          </div>

          <section class="panel-filtros" aria-label="Filtros del panel">
            <h2>1. Filtros de revisión</h2>
            <div class="filtros">
              <label>
                Buscar
                <input id="buscar" type="search" placeholder="Paciente, fármaco o diagnóstico"/>
              </label>
              <label>
                Estado
                <select id="estado">
                  <option value="">Todos</option>
                  <option value="alerta">Alerta</option>
                  <option value="no_evaluado">No evaluado</option>
                  <option value="con_recomendacion">Con recomendación</option>
                </select>
              </label>
              <label>
                Servicio
                <select id="servicio">
                  <option value="">Todos</option>
                  <xsl:for-each select="$filas[generate-id()=generate-id(key('servicios',servicio)[1])]">
                    <xsl:sort select="servicio"/>
                    <option value="{servicio}"><xsl:value-of select="servicio"/></option>
                  </xsl:for-each>
                </select>
              </label>
              <button id="limpiar" type="button">Limpiar filtros</button>
            </div>
            <p id="contador" role="status" aria-live="polite">
              <xsl:text>Mostrando </xsl:text>
              <xsl:value-of select="count($filas)"/>
              <xsl:text> prescripciones (los totales de arriba no cambian al filtrar).</xsl:text>
            </p>
            <noscript>Los filtros requieren JavaScript. Todos los resultados se muestran en la tabla inferior.</noscript>
          </section>

          <section>
            <h2>2. Prescripciones y recomendaciones</h2>
            <div class="tabla-wrap">
              <table id="prescripciones">
                <thead>
                  <tr>
                    <th>Paciente y servicio</th>
                    <th>Fármaco y diagnóstico</th>
                    <th>Estado</th>
                    <th>Detalle farmacogenético</th>
                  </tr>
                </thead>
                <tbody>
                  <xsl:for-each select="$filas">
                    <!-- Ordenar la salida ya reducida en XSLT evita el sort bloqueante
                         de MongoDB sobre documentos intermedios grandes en Atlas M0. -->
                    <xsl:sort select="number(estado='no_evaluado') + 2 * number(estado='con_recomendacion')" data-type="number"/>
                    <xsl:sort select="servicio"/>
                    <xsl:sort select="paciente_id"/>
                    <xsl:sort select="indice_prescripcion" data-type="number"/>
                    <tr data-estado="{estado}" data-servicio="{servicio}">
                      <xsl:if test="alerta='true'">
                        <xsl:attribute name="class">fila-alerta</xsl:attribute>
                      </xsl:if>
                      <td>
                        <strong class="mono"><xsl:value-of select="paciente_id"/></strong>
                        <span class="sub"><xsl:value-of select="servicio"/></span>
                        <span class="sub">
                          <xsl:choose>
                            <xsl:when test="string(edad)">
                              <xsl:value-of select="edad"/>
                              <xsl:text> años</xsl:text>
                            </xsl:when>
                            <xsl:otherwise>Edad no disponible</xsl:otherwise>
                          </xsl:choose>
                        </span>
                      </td>
                      <td>
                        <span class="principal"><xsl:value-of select="nombre_farmaco"/></span>
                        <span class="sub mono">
                          <xsl:value-of select="farmaco_ref"/>
                          <xsl:if test="normalize-space(atc) != ''">
                            <xsl:text> / </xsl:text>
                            <xsl:value-of select="atc"/>
                          </xsl:if>
                        </span>
                        <div class="bloque-diagnostico">
                          <xsl:value-of select="diagnostico"/>
                          <span class="sub mono">
                            <xsl:text>SNOMED CT: </xsl:text>
                            <xsl:value-of select="diagnostico_snomed"/>
                          </span>
                        </div>
                        <span class="sub">
                          <xsl:text>Pauta: </xsl:text>
                          <xsl:value-of select="dosis/valor"/>
                          <xsl:text> </xsl:text>
                          <xsl:value-of select="dosis/unidad"/>
                          <xsl:text>, </xsl:text>
                          <xsl:value-of select="dosis/frecuencia"/>
                          <xsl:text>, </xsl:text>
                          <xsl:value-of select="dosis/via"/>
                        </span>
                      </td>
                      <td>
                        <span class="estado {estado}">
                          <xsl:choose>
                            <xsl:when test="estado='alerta'">Alerta</xsl:when>
                            <xsl:when test="estado='no_evaluado'">Sin evaluar</xsl:when>
                            <xsl:otherwise>Con recomendación</xsl:otherwise>
                          </xsl:choose>
                        </span>
                        <xsl:if test="alerta='true' and evaluacion_incompleta='true'">
                          <p class="nota-estado">Faltan algunos datos por evaluar.</p>
                        </xsl:if>
                        <xsl:if test="estado='con_recomendacion'">
                          <p class="nota-estado">Sin prioridad alta.</p>
                        </xsl:if>
                        <xsl:if test="motivos/item">
                          <ul class="motivos">
                            <xsl:for-each select="motivos/item">
                              <li><xsl:value-of select="."/></li>
                            </xsl:for-each>
                          </ul>
                        </xsl:if>
                      </td>
                      <td>
                        <details>
                          <summary>
                            <xsl:text>Ver datos y recomendaciones (</xsl:text>
                            <xsl:value-of select="count(recomendaciones/item)"/>
                            <xsl:text>)</xsl:text>
                          </summary>
                          <p>
                            <strong>Genes enlazados:</strong>
                            <xsl:for-each select="genes_en_catalogo/item">
                              <xsl:text> </xsl:text>
                              <span class="mono"><xsl:value-of select="."/></span>
                            </xsl:for-each>
                          </p>
                          <ul>
                            <xsl:for-each select="genotipos/item">
                              <li>
                                <strong class="mono"><xsl:value-of select="gen"/></strong>
                                <xsl:text>: </xsl:text>
                                <span class="mono"><xsl:value-of select="diplotipo"/></span>
                                <xsl:text> - </xsl:text>
                                <xsl:value-of select="fenotipo"/>
                                <xsl:text> (</xsl:text>
                                <xsl:value-of select="estado"/>
                                <xsl:text>; </xsl:text>
                                <xsl:value-of select="prioridad_ehr"/>
                                <xsl:text>)</xsl:text>
                              </li>
                            </xsl:for-each>
                          </ul>
                          <h3>Recomendaciones coincidentes</h3>
                          <xsl:choose>
                            <xsl:when test="recomendaciones/item">
                              <xsl:apply-templates select="recomendaciones/item" mode="regla"/>
                            </xsl:when>
                            <xsl:otherwise>
                              <p>No hay recomendación aplicable con los datos disponibles.</p>
                            </xsl:otherwise>
                          </xsl:choose>
                          <xsl:if test="candidatas_contexto/item">
                            <h3>Pendientes de contexto</h3>
                            <p>Falta comprobar la población o el historial del paciente para aplicar estas reglas.</p>
                            <xsl:apply-templates select="candidatas_contexto/item" mode="regla"/>
                          </xsl:if>
                          <p class="muted">
                            <xsl:text>Reglas no evaluadas: </xsl:text>
                            <xsl:value-of select="total_reglas_no_evaluadas"/>
                            <xsl:text>. Coincidencias No Recommendation: </xsl:text>
                            <xsl:value-of select="total_sin_recomendacion_cpic"/>
                            <xsl:text>.</xsl:text>
                          </p>
                        </details>
                      </td>
                    </tr>
                  </xsl:for-each>
                </tbody>
              </table>
            </div>
            <p id="vacio" class="vacio">
              <xsl:if test="$filas">
                <xsl:attribute name="hidden">hidden</xsl:attribute>
              </xsl:if>
              <xsl:text>No hay prescripciones para mostrar con esta selección.</xsl:text>
            </p>
          </section>

          <footer>
            <xsl:text>Documento generado mediante XSLT 1.0 a partir de las colecciones pacientes, farmacogenes y farmacos de FarmacoGen (HL7 FHIR R4, SNOMED CT, HGNC, RxNorm, ATC y CPIC).</xsl:text>
          </footer>
        </div>

        <script><![CDATA[
          (() => {
            const rows = [...document.querySelectorAll('#prescripciones tbody tr')];
            const search = document.getElementById('buscar');
            const status = document.getElementById('estado');
            const service = document.getElementById('servicio');
            const normalize = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
            const indexed = rows.map(row => ({row, text: normalize(row.textContent)}));
            function filter() {
              const term = normalize(search.value.trim());
              let visible = 0;
              for (const {row, text} of indexed) {
                const match = (!term || text.includes(term))
                  && (!status.value || row.dataset.estado === status.value)
                  && (!service.value || row.dataset.servicio === service.value);
                row.hidden = !match;
                if (match) visible++;
              }
              document.getElementById('contador').textContent =
                `Mostrando ${visible} de ${rows.length} prescripciones (los totales de arriba no cambian al filtrar).`;
              document.getElementById('vacio').hidden = visible !== 0;
            }
            search.addEventListener('input', filter);
            status.addEventListener('change', filter);
            service.addEventListener('change', filter);
            document.getElementById('limpiar').addEventListener('click', () => {
              search.value = '';
              status.value = '';
              service.value = '';
              filter();
            });
          })();
        ]]></script>
      </body>
    </html>
  </xsl:template>

  <xsl:template match="item" mode="regla">
    <article class="regla">
      <p>
        <strong>
          <xsl:value-of select="tipo"/>
          <xsl:text> - </xsl:text>
          <xsl:value-of select="clasificacion"/>
        </strong>
        <xsl:text> (Población CPIC: </xsl:text>
        <xsl:value-of select="poblacion"/>
        <xsl:text>)</xsl:text>
      </p>
      <ul>
        <xsl:for-each select="condiciones/item">
          <li>
            <span class="mono"><xsl:value-of select="gen"/></span>
            <xsl:text> - </xsl:text>
            <xsl:value-of select="tipo"/>
            <xsl:text>: </xsl:text>
            <xsl:value-of select="valor"/>
          </li>
        </xsl:for-each>
      </ul>
      <p class="texto-cpic">
        <strong>Implicación: </strong>
        <xsl:value-of select="implicacion"/>
      </p>
      <p class="texto-cpic">
        <strong>Recomendación CPIC: </strong>
        <xsl:value-of select="accion"/>
      </p>
      <p>
        <xsl:choose>
          <xsl:when test="starts-with(guia/url,'https://') or starts-with(guia/url,'http://')">
            <a href="{guia/url}" target="_blank" rel="noopener noreferrer">
              <xsl:value-of select="guia/nombre"/>
            </a>
          </xsl:when>
          <xsl:otherwise>
            <xsl:value-of select="guia/nombre"/>
          </xsl:otherwise>
        </xsl:choose>
      </p>
    </article>
  </xsl:template>
</xsl:stylesheet>
