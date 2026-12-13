<?xml version="1.0" encoding="UTF-8"?>
<!-- Q1: panel de revisión farmacogenética. Entrada: respuesta/item del script T2. -->
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
  <xsl:output method="html" encoding="UTF-8" indent="yes"/>
  <xsl:param name="modo_prueba" select="'false'"/>
  <xsl:key name="servicios" match="respuesta/item" use="servicio"/>
  <xsl:template match="/">
    <xsl:variable name="filas" select="respuesta/item"/>
    <html lang="es">
      <head>
        <meta charset="UTF-8"/>
        <meta name="viewport" content="width=device-width, initial-scale=1"/>
        <title>FarmacoGen | Panel de alertas</title>
        <style><![CDATA[
          :root { --azul:#0b5394; --fondo:#f4f6f9; --texto:#1f2933; }
          * { box-sizing:border-box; } body { margin:0; color:var(--texto); background:var(--fondo); font:15px/1.5 "Segoe UI",Arial,sans-serif; }
          header { background:var(--azul); color:white; padding:24px max(24px,calc((100% - 1320px)/2)); }
          header p { margin:5px 0; opacity:.9; } h1 { margin:0; font-size:28px; } h2 { font-size:19px; margin:0 0 12px; }
          main { max-width:1370px; margin:auto; padding:24px; } .tarjetas { display:grid; grid-template-columns:repeat(4,1fr); gap:16px; }
          .tarjeta,.panel { background:white; border:1px solid #dce3eb; border-radius:9px; padding:18px; margin-bottom:18px; }
          .cifra { font-size:30px; font-weight:700; color:var(--azul); } .tarjeta small { display:block; color:#52606d; }
          .aviso { border-left:4px solid #b77900; padding:12px 16px; background:#fff8e6; margin-bottom:20px; }
          .filtros { display:flex; flex-wrap:wrap; gap:15px; align-items:end; } label { display:flex; flex-direction:column; gap:5px; font-weight:600; }
          input,select,button { font:inherit; border:1px solid #9aabbc; border-radius:5px; padding:8px 10px; background:white; color:var(--texto); }
          input { min-width:260px; } button { cursor:pointer; } button:hover { background:#e8eef6; } :focus-visible { outline:3px solid #4285b4; outline-offset:2px; }
          .tabla { overflow-x:auto; } table { width:100%; border-collapse:collapse; } th { background:#e8eef6; text-align:left; padding:12px; white-space:nowrap; }
          td { padding:12px; border-bottom:1px solid #dce3eb; vertical-align:top; } .fila-alerta { border-left:4px solid #b42318; }
          .estado { display:inline-block; padding:4px 9px; border-radius:5px; font-size:13px; font-weight:600; }
          .alerta { background:#fde2df; color:#8d2018; } .no_evaluado { background:#fff0c2; color:#765000; } .con_recomendacion { background:#e6edf7; color:#184b75; }
          .codigo { font-family:Consolas,monospace; font-size:12px; color:#52606d; } small { font-size:12px; } .muted { color:#52606d; }
          details { min-width:310px; max-width:650px; } summary { cursor:pointer; color:var(--azul); font-weight:600; }
          .regla { padding:12px; margin:12px 0; background:#f7f9fc; border:1px solid #dce3eb; border-radius:5px; } .regla p { margin:7px 0; }
          .texto-cpic { white-space:pre-line; } a { color:#07548c; } ul { padding-left:20px; } .motivos { font-size:13px; }
          .vacio { padding:30px; text-align:center; } [hidden] { display:none !important; } .demo { font-weight:700; background:#fff0c2; color:#765000; padding:8px; }
          footer { max-width:1370px; padding:0 24px 24px; margin:auto; color:#52606d; font-size:13px; }
          @media(max-width:800px) { .tarjetas { grid-template-columns:repeat(2,1fr); } main { padding:12px; } h1 { font-size:24px; } }
          @media print { .filtros,button { display:none; } body { background:white; } header { color:black; background:white; } .panel { padding:0; border:0; } details { max-width:none; } }
        ]]></style>
      </head>
      <body>
        <header>
          <h1>Panel de alertas del farmacéutico</h1>
          <p>FarmacoGen · Prescripciones activas de pacientes con registro activo</p>
          <xsl:if test="$filas"><p>Evaluación: <xsl:value-of select="$filas[1]/fecha_evaluacion"/></p></xsl:if>
          <xsl:if test="$modo_prueba='true'"><p class="demo">MUESTRA DE PRUEBA — resultados sintéticos de validación, no ejecución de Atlas</p></xsl:if>
        </header>
        <main>
          <div class="tarjetas">
            <div class="tarjeta"><div class="cifra"><xsl:value-of select="count($filas)"/></div><small>Prescripciones revisadas</small></div>
            <div class="tarjeta"><div class="cifra"><xsl:value-of select="count($filas[estado='alerta'])"/></div><small>Con alerta de prioridad genética</small></div>
            <div class="tarjeta"><div class="cifra"><xsl:value-of select="count($filas[estado='no_evaluado'])"/></div><small>No evaluadas por completo, sin alerta confirmada</small></div>
            <div class="tarjeta"><div class="cifra"><xsl:value-of select="count($filas[estado='con_recomendacion'])"/></div><small>Con recomendación, sin prioridad genética alta</small></div>
          </div>
          <div class="aviso">
            <strong>Cómo leer el panel.</strong> Una alerta combina una recomendación coincidente con prioridad EHR alta en un criterio genético que cumple la regla. La fuerza «Strong / Moderate / Optional» no es una escala de gravedad.
            «No evaluado» y la ausencia de alerta no significan ausencia de riesgo. Los textos CPIC se muestran completos para su revisión; no se calcula ni modifica la dosis prescrita.
          </div>
          <section class="panel" aria-label="Filtros del panel">
            <div class="filtros">
              <label>Buscar<input id="buscar" type="search" placeholder="Paciente, fármaco o diagnóstico"/></label>
              <label>Estado<select id="estado"><option value="">Todos</option><option value="alerta">Alerta</option><option value="no_evaluado">No evaluado</option><option value="con_recomendacion">Con recomendación</option></select></label>
              <label>Servicio<select id="servicio"><option value="">Todos</option>
                <xsl:for-each select="$filas[generate-id()=generate-id(key('servicios',servicio)[1])]"><xsl:sort select="servicio"/><option value="{servicio}"><xsl:value-of select="servicio"/></option></xsl:for-each>
              </select></label>
              <button id="limpiar" type="button">Limpiar filtros</button>
            </div>
            <p id="contador" role="status" aria-live="polite">Mostrando <xsl:value-of select="count($filas)"/> prescripciones. Las tarjetas resumen el conjunto completo.</p>
            <noscript>Los filtros requieren JavaScript. Todos los resultados se muestran debajo.</noscript>
          </section>
          <section class="panel tabla">
            <h2>Prescripciones y recomendaciones</h2>
            <table id="prescripciones">
              <thead><tr><th>Paciente / servicio</th><th>Fármaco / diagnóstico</th><th>Estado</th><th>Detalle farmacogenético</th></tr></thead>
              <tbody>
                <xsl:for-each select="$filas">
                  <!-- Ordenar la salida ya reducida en XSLT evita el sort bloqueante
                       de MongoDB sobre documentos intermedios grandes en Atlas M0. -->
                  <xsl:sort select="number(estado='no_evaluado') + 2 * number(estado='con_recomendacion')" data-type="number"/>
                  <xsl:sort select="servicio"/>
                  <xsl:sort select="paciente_id"/>
                  <xsl:sort select="indice_prescripcion" data-type="number"/>
                  <tr data-estado="{estado}" data-servicio="{servicio}">
                    <xsl:if test="alerta='true'"><xsl:attribute name="class">fila-alerta</xsl:attribute></xsl:if>
                    <td><strong><xsl:value-of select="paciente_id"/></strong><br/><xsl:value-of select="servicio"/><br/>
                      <small><xsl:choose><xsl:when test="string(edad)"><xsl:value-of select="edad"/> años</xsl:when><xsl:otherwise>Edad no disponible</xsl:otherwise></xsl:choose></small>
                    </td>
                    <td><strong><xsl:value-of select="nombre_farmaco"/></strong><br/><span class="codigo"><xsl:value-of select="farmaco_ref"/> · <xsl:value-of select="atc"/></span>
                      <p><xsl:value-of select="diagnostico"/><br/><small>SNOMED CT: <xsl:value-of select="diagnostico_snomed"/></small></p>
                      <small>Pauta registrada: <xsl:value-of select="dosis/valor"/><xsl:text> </xsl:text><xsl:value-of select="dosis/unidad"/> · <xsl:value-of select="dosis/frecuencia"/> · <xsl:value-of select="dosis/via"/></small>
                    </td>
                    <td><span class="estado {estado}"><xsl:choose><xsl:when test="estado='alerta'">Alerta</xsl:when><xsl:when test="estado='no_evaluado'">No evaluado por completo</xsl:when><xsl:otherwise>Con recomendación</xsl:otherwise></xsl:choose></span>
                      <xsl:if test="alerta='true' and evaluacion_incompleta='true'"><p><small>Además hay aspectos no evaluados.</small></p></xsl:if>
                      <xsl:if test="estado='con_recomendacion'"><p><small>Sin prioridad genética alta en las coincidencias.</small></p></xsl:if>
                      <xsl:if test="motivos/item"><ul class="motivos"><xsl:for-each select="motivos/item"><li><xsl:value-of select="."/></li></xsl:for-each></ul></xsl:if>
                    </td>
                    <td><details><summary>Ver datos y recomendaciones (<xsl:value-of select="count(recomendaciones/item)"/>)</summary>
                      <p><strong>Genes enlazados:</strong><xsl:for-each select="genes_en_catalogo/item"><xsl:text> </xsl:text><xsl:value-of select="."/></xsl:for-each></p>
                      <ul><xsl:for-each select="genotipos/item"><li><strong><xsl:value-of select="gen"/></strong>: <xsl:value-of select="diplotipo"/> — <xsl:value-of select="fenotipo"/> <small>(<xsl:value-of select="estado"/>; <xsl:value-of select="prioridad_ehr"/>)</small></li></xsl:for-each></ul>
                      <h3>Recomendaciones coincidentes</h3>
                      <xsl:choose><xsl:when test="recomendaciones/item"><xsl:apply-templates select="recomendaciones/item" mode="regla"/></xsl:when><xsl:otherwise><p>No se ha confirmado una recomendación evaluable con los datos disponibles.</p></xsl:otherwise></xsl:choose>
                      <xsl:if test="candidatas_contexto/item"><h3>Coincidencia genética: contexto clínico pendiente</h3><p>Estas reglas no se cuentan como alertas ni como recomendaciones confirmadas. Falta verificar su población o situación clínica.</p><xsl:apply-templates select="candidatas_contexto/item" mode="regla"/></xsl:if>
                      <p class="muted">Reglas no evaluadas: <xsl:value-of select="total_reglas_no_evaluadas"/>. Coincidencias «No Recommendation»: <xsl:value-of select="total_sin_recomendacion_cpic"/>.</p>
                    </details></td>
                  </tr>
                </xsl:for-each>
              </tbody>
            </table>
            <p id="vacio" class="vacio"><xsl:if test="$filas"><xsl:attribute name="hidden">hidden</xsl:attribute></xsl:if>No hay prescripciones para mostrar con esta selección.</p>
          </section>
        </main>
        <footer>Prototipo académico con pacientes sintéticos. Fuentes: CPIC y registros FHIR del proyecto. La evaluación conjunta exige cumplir todos los criterios de una regla. Actividad genética no almacenada, resultados ausentes o indeterminados y contexto clínico desconocido se conservan como no evaluados.</footer>
        <script><![CDATA[
          (() => {
            const rows = [...document.querySelectorAll('#prescripciones tbody tr')];
            const search = document.getElementById('buscar');
            const status = document.getElementById('estado');
            const service = document.getElementById('servicio');
            const normalize = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
            const indexed = rows.map(row => ({row, text:normalize(row.textContent)}));
            function filter() {
              const term = normalize(search.value.trim());
              let visible = 0;
              for (const {row,text} of indexed) {
                const match = (!term || text.includes(term)) && (!status.value || row.dataset.estado === status.value) && (!service.value || row.dataset.servicio === service.value);
                row.hidden = !match; if (match) visible++;
              }
              document.getElementById('contador').textContent = `Mostrando ${visible} de ${rows.length} prescripciones. Las tarjetas resumen el conjunto completo.`;
              document.getElementById('vacio').hidden = visible !== 0;
            }
            search.addEventListener('input', filter); status.addEventListener('change', filter); service.addEventListener('change', filter);
            document.getElementById('limpiar').addEventListener('click', () => {search.value='';status.value='';service.value='';filter();});
          })();
        ]]></script>
      </body>
    </html>
  </xsl:template>
  <xsl:template match="item" mode="regla">
    <article class="regla">
      <p><strong><xsl:value-of select="tipo"/> · <xsl:value-of select="clasificacion"/></strong> · Población CPIC: <xsl:value-of select="poblacion"/></p>
      <ul><xsl:for-each select="condiciones/item"><li><xsl:value-of select="gen"/> — <xsl:value-of select="tipo"/>: <xsl:value-of select="valor"/></li></xsl:for-each></ul>
      <p class="texto-cpic"><strong>Implicación: </strong><xsl:value-of select="implicacion"/></p>
      <p class="texto-cpic"><strong>Texto de la recomendación CPIC: </strong><xsl:value-of select="accion"/></p>
      <p><xsl:choose><xsl:when test="starts-with(guia/url,'https://') or starts-with(guia/url,'http://')"><a href="{guia/url}" target="_blank" rel="noopener noreferrer"><xsl:value-of select="guia/nombre"/></a></xsl:when><xsl:otherwise><xsl:value-of select="guia/nombre"/></xsl:otherwise></xsl:choose></p>
    </article>
  </xsl:template>
</xsl:stylesheet>
