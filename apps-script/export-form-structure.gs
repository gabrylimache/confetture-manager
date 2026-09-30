/**
 * Confetture Manager — esporta la STRUTTURA di un Google Form in un file JSON.
 *
 * COME SI USA
 * 1. Apri il Google Form -> menu ⋮ (tre puntini) -> "Editor di script".
 * 2. Incolla questo file (sostituendo il contenuto di Code.gs) e salva.
 * 3. Seleziona la funzione "exportFormStructure" e premi "Esegui".
 *    La prima volta Google chiede le autorizzazioni (Form + Drive): è il TUO script sul TUO form.
 * 4. Nel "Log di esecuzione" compare il link al file "form-structure-….json" creato nel tuo Drive.
 *    Scaricalo e caricalo in Confetture Manager.
 *
 * NOTE
 * - Le OPZIONI dei checkbox non hanno un ID in Google Forms (solo il testo): per questo
 *   vengono esportate come testo, nell'ordine in cui compaiono nel Form.
 * - Le DOMANDE (item) hanno un ID stabile: viene esportato come "item_id".
 * - Le risposte NON vengono lette: quelle si importano dal CSV scaricato da Google Sheets.
 * - Questo script non modifica il Form.
 */

var SCHEMA_VERSION = 1;

function exportFormStructure() {
  var form = FormApp.getActiveForm();
  var items = form.getItems();

  var out = {
    schema_version: SCHEMA_VERSION,
    exported_at: new Date().toISOString(),
    form_id: form.getId(),
    form_title: form.getTitle(),
    items: []
  };

  items.forEach(function (item) {
    var type = item.getType();
    var entry = {
      item_id: String(item.getId()),
      index: item.getIndex(),
      title: item.getTitle(),
      help_text: item.getHelpText(),
      type: String(type),          // es. "CHECKBOX", "TEXT", "PARAGRAPH_TEXT", "SECTION_HEADER"
      choices: [],
      has_other: false
    };

    if (type === FormApp.ItemType.CHECKBOX) {
      var cb = item.asCheckboxItem();
      entry.choices = cb.getChoices().map(function (c) { return c.getValue(); });
      entry.has_other = cb.hasOtherOption();
    } else if (type === FormApp.ItemType.MULTIPLE_CHOICE) {
      var mc = item.asMultipleChoiceItem();
      entry.choices = mc.getChoices().map(function (c) { return c.getValue(); });
      entry.has_other = mc.hasOtherOption();
    } else if (type === FormApp.ItemType.LIST) {
      var li = item.asListItem();
      entry.choices = li.getChoices().map(function (c) { return c.getValue(); });
    }

    out.items.push(entry);
  });

  var json = JSON.stringify(out, null, 2);
  var safeTitle = form.getTitle().replace(/[^\w\-]+/g, '_').substring(0, 60);
  var fileName = 'form-structure-' + safeTitle + '.json';
  var file = DriveApp.createFile(fileName, json, MimeType.PLAIN_TEXT);

  Logger.log('File creato: ' + file.getName());
  Logger.log('Link: ' + file.getUrl());
  Logger.log('Domande esportate: ' + out.items.length);
}
