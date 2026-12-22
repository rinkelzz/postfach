# Änderungen

Alle nennenswerten Änderungen an diesem Projekt. Versionen nach [Semantic Versioning](https://semver.org/lang/de/).

## [0.11.0] – 2026-12-22

### Neu
- Unter **Mein Zugang → MCP-Zugriff** pro Konto getrennt das Verschieben von Mails und das Erstellen von Ordnern freigeben. Beide Rechte sind nach dem Update ausgeschaltet.
- Ordner auflisten, Unterordner erstellen und bis zu 50 Mails aus einem Quellordner im selben Konto verschieben. Verschieben erfordert IMAP MOVE. Der Papierkorb bleibt der Löschfunktion vorbehalten.
- MCP-Suche nach Konto und Ordner filtern und weitere Seiten mit jeweils bis zu 30 Treffern abrufen.

## [0.10.0] – 2026-12-22

### Neu
- Unter **Mein Zugang → MCP-Zugriff** lassen sich Lesen und Verschieben in den Papierkorb für jedes eigene Mailkonto einzeln freigeben. Beide Rechte sind zunächst ausgeschaltet.
- Jede Freigabe erlaubt die Suche in Kopfzeilen aller synchronisierten Ordner. Lesen ruft den Text ohne Änderung des Gelesen-Status ab. Löschen erfordert IMAP MOVE und einen Papierkorb. Endgültiges Löschen ist über MCP ausgeschlossen.
- Der persönliche Schlüssel lässt sich widerrufen. Aufrufe werden protokolliert. Die Verbindung erfordert einen MCP-Client mit Bearer-Unterstützung oder ein authentifiziertes Gateway.

## [0.9.0] – 2026-12-07

### Neu
- **Auf der NAS ablegen:** Mit dem neuen Knopf „Auf der NAS ablegen“ beim Lesen einer Mail landen die Mail als **PDF** und die **Anhänge** direkt
  in einem Ordner auf der NAS – ohne erst herunterzuladen. Im Dialog wählt man, was abgelegt wird, kann jeden
  Dateinamen ändern (Vorschlag fürs PDF: „2026-12-07 Absender – Betreff.pdf“), klickt sich durch die Ordner und legt bei
  Bedarf einen neuen an. Das gleiche Symbol neben jedem Anhang öffnet den Dialog nur für diesen Anhang. Der zuletzt benutzte Ordner ist
  beim nächsten Mal schon gewählt.
- **Das PDF** enthält Firmenlogo und -namen, Betreff, Von, An, Kopie, Datum, den Text der Mail und die Liste der Anhänge,
  dazu Seitenzahlen. Es entsteht ohne Zusatzbibliotheken – HTML-Mails kommen als Text hinein, ohne Bilder und Layout.
- **Vorhandene Dateien werden nie überschrieben:** Bei gleichem Namen hängt Postfach „(2)“, „(3)“ … an.
- **Verwaltung → Ablage:** Der Admin schaltet ein, welche freigegebenen Ordner in Frage kommen, und sieht, ob der
  Paketbenutzer `postfach` dort schreiben darf.
- **Rechte wie in DSM:** Wer sich mit seinem DSM-Konto anmeldet (DSM-Fenster oder DSM-Passwort), sieht nur Freigaben,
  in die er in DSM schreiben darf – in „homes“ nur den eigenen Ordner. Benutzern mit eigenem Passwort hakt der Admin die
  Freigaben unter „Benutzer → Bearbeiten“ an.
- Jede Ablage und jeder neue Ordner steht im Änderungsprotokoll (neue Kategorie „Ablage auf der NAS“).

### Technik
- Datenbank-Migration 6 (Schema-Version 6): Tabellen `shares` und `share_access`, Spalte `users.dsm_synced_at`.
## [0.8.1] – 2026-12-06

### Behoben
- Fehlermeldungen beim Versand (z. B. Testmail, Senden, IMAP) kamen nur als „Fehler 502“ an: der Webserver von DSM ersetzt
  5xx-Antworten durch eine eigene Seite. Solche Fehler kommen jetzt als 400 mit dem echten Grund
  (z. B. „Anmeldung am Mailserver fehlgeschlagen“).

## [0.8.0] – 2026-12-05

### Neu
- **Problem melden**: öffnet ein GitHub-Issue, in dem App-, DSM- und Python-Version sowie das Design schon
  eingetragen sind. Neue Issue-Vorlagen „Fehler melden“ und „Idee oder Wunsch“ mit Hinweis, keine persönlichen
  Daten einzutragen; Kunden werden aufs Support-Portal verwiesen.

### Behoben
- `opentelemetry-api` 1.46 (kommt mit neuem FastAPI) brach jede Anfrage – wird über `constraints.txt` ausgeschlossen.

## [0.7.0] – 2026-12-03

### Neu
- **Erreichbarkeit** unter *Verwaltung → System*: „Direkt im Netzwerk erreichbar (`http://NAS:8810`)“ lässt sich
  abschalten. Dann geht es nur noch über das DSM-Fenster und den Reverse Proxy von DSM mit `https://` – Passwörter
  (auch die von DSM-Konten) laufen nie unverschlüsselt durchs Heimnetz. Die App startet nach dem Umschalten selbst neu.
  Neue Installationen sind nur noch über die NAS selbst erreichbar; bestehende bleiben wie bisher erreichbar,
  Admins sehen dann einen gelben Hinweis.

### Sicherheit
- **Schutz vor Clickjacking:** Seiten und API-Antworten dürfen nur noch von der App selbst in einen Rahmen geladen
  werden (`frame-ancestors 'self'`, `X-Frame-Options`). Das DSM-Fenster läuft über `app.cgi` und ist nicht betroffen.
- **DSM-Fenster (`app.cgi`):** ändernde Anfragen von fremden Webseiten (`Sec-Fetch-Site`/`Origin`) werden abgelehnt –
  zusätzlich zum CSRF-Schutz (SynoToken) von DSM.

## [0.6.1] – 2026-12-03

### Neu
- **Zentrale Paketquelle `https://paket.lapalutschi.de`** – jedes Release landet zusätzlich dort (per FTPS aus GitHub
  Actions). Eine Quelle für alle Lapalutschi-Apps: Im Paket-Zentrum sind sie unter *Community* zu sehen und
  lassen sich dort auch neu installieren. Der Hinweis unter *Updates* empfiehlt jetzt diese Quelle; die
  eingebaute Paketquelle `http://127.0.0.1:8810/spk` bleibt als Variante ohne Internet erhalten.

## [0.6.0] – 2026-12-02

### Verbessert
- **Neues Erscheinungsbild:** Statt Emojis gibt es jetzt einheitliche Symbole (Lucide) in einer Größe und Strichstärke –
  sie sehen auf jedem Gerät gleich aus und nehmen die Textfarbe an, auch in den Designs „Dunkel“ und „Warm & groß“.
- **Lesebereich aufgeräumt:** „Antworten“ ist jetzt der Hauptknopf, daneben „Allen antworten“ und „Weiterleiten“ als
  Symbole. Löschen und Markieren stehen rechts, „Als ungelesen markieren“, „Regel für diesen Absender“ und
  „Verschieben nach …“ im Menü „Weitere Aktionen“ (⋯). Am Handy passt die Leiste in eine Zeile statt in vier.
- Ordnerbaum ruhiger: Kontonamen in normaler Schrift statt in Großbuchstaben, Zeilen gleich hoch, Symbole in einer Spalte.
- Auswahlkästchen in der Liste erscheinen erst beim Darüberfahren oder im Auswahlmodus (am Touchgerät immer).
- Einheitliche Abstände und Höhen (Knöpfe und Felder 36 px), weniger Schriftstärken, einheitliche Ecken je Design,
  sichtbarer Tastatur-Fokus. Das Design „Synology DSM“ hat keinen Verlauf mehr in der Kopfzeile.
- Die Post-Ansicht passt sich der Höhe der Kopfzeile an (z. B. bei „Warm & groß“ oder großem Firmenlogo).

## [0.5.2] – 2026-11-24

### Behoben
- Bei langer Suche (oder langem Ordnernamen) wurde oben in der Liste der Knopf „Abrufen“ abgeschnitten. Der Titel wird
  jetzt gekürzt, die Knöpfe bleiben immer sichtbar; bei schmalem Fenster zeigt „Abrufen“ nur noch das Symbol ↻.

## [0.5.1] – 2026-11-23

### Verbessert
- Gmail-Anleitung: erklärt, was zu tun ist, wenn Google bei den App-Passwörtern „Die gesuchte Einstellung ist für Ihr
  Konto nicht verfügbar“ meldet (zweiter Schritt nur mit Passkey/Sicherheitsschlüssel, Firmenkonto, Erweiterte Sicherheit).

## [0.5.0] – 2026-11-23

### Neu
- **Mehrere Mails auf einmal:** Häkchen vor jeder Mail (Umschalt-Klick wählt einen Bereich, „Alle“ alle geladenen).
  Ausgewählte Mails löschen (Papierkorb, Taste Entf), verschieben oder als gelesen/ungelesen markieren – je Konto mit
  einer einzigen Verbindung zum Server.
- **Adressbuch** (eigener Reiter): Wem man schreibt und wer einem schreibt, wird automatisch gesammelt – aus dem
  Posteingang, dem „Gesendet“-Ordner und beim Senden. Technische Absender (noreply, mailer-daemon, newsletter …) und die
  eigenen Adressen bleiben draußen. Kontakte lassen sich von Hand anlegen und bearbeiten (Name, Firma, Telefon, Notiz);
  von Hand gepflegte Namen werden nicht mehr überschrieben, gelöschte Kontakte kommen nicht automatisch wieder.
  Jeder Benutzer hat sein eigenes Adressbuch – auch Admins sehen fremde nicht.
- **Vorschläge beim Tippen** in An, Kopie und Blindkopie – häufig angeschriebene zuerst, mit Pfeiltasten und Enter.
- **Gmail:** Beim Eintragen einer Gmail-Adresse zeigt Postfach jetzt die Schritte zum App-Passwort mit direkten Links
  (Bestätigung in zwei Schritten, App-Passwörter, Hilfe von Google).

## [0.4.0] – 2026-11-23

### Neu: Microsoft 365
- **Mit Microsoft 365 verbinden** (unter **Konten**): Postfach zeigt einen Code, man meldet sich auf
  microsoft.com/devicelogin an (auf jedem Gerät, auch am Handy) – fertig. Braucht keine https-Adresse und keine
  Weiterleitung zur NAS. Abruf (inkl. IDLE) und Versand laufen per OAuth2 (XOAUTH2) statt mit Passwort.
- Einrichtung durch den Admin unter **Verwaltung → Einstellungen → Microsoft 365**: Client-ID und Mandant der eigenen
  App-Registrierung in Entra ID – mit Schritt-für-Schritt-Anleitung. Ein Client-Geheimnis ist nicht nötig.
- Admins können Microsoft-Konten auch für ihre Benutzer verbinden (**Verwaltung → Mailkonten**).
- Tokens werden wie Passwörter verschlüsselt gespeichert, nie an den Browser gegeben und nicht gesichert; der
  Zugriffstoken wird automatisch erneuert. Ist die Anmeldung abgelaufen oder widerrufen, steht am Konto
  „Neu verbinden“ – dabei muss es dasselbe Microsoft-Konto sein.
- Verständliche Fehlermeldungen für die typischen Stolpersteine (öffentliche Clientflows aus, Zustimmung fehlt,
  „Authentifiziertes SMTP“ beim Postfach aus).

Gmail bleibt bewusst beim **App-Passwort**: Google lässt Apps mit Mailzugriff ohne kostenpflichtige Prüfung nur im
Testmodus laufen, und dort müsste man sich alle 7 Tage neu anmelden.

## [0.3.1] – 2026-11-23

### Behoben
- **Paket-Zentrum zeigte ein Update manchmal erst verspätet an:** Fragte das Paket-Zentrum direkt nach dem Start der App,
  kannte Postfach die neueste Version noch nicht und antwortete mit einer leeren Liste – die DSM sich eine Weile merkt.
  Jetzt fragt die Paketquelle in dem Fall sofort bei GitHub nach; die SPK wird im Hintergrund auf die NAS geladen.

## [0.3.0] – 2026-11-23

### Neu: Regeln
- Regeln für **neue Mails im Posteingang** (unter **Konten → Regeln**). Sie laufen auf der NAS – auch wenn Postfach
  gerade nicht offen ist – und dank IDLE meist Sekunden nach dem Eingang.
- Bedingungen: Absender, Empfänger (An/Kopie), Betreff, Text, hat Anhang – mit „enthält“, „enthält nicht“, „ist gleich“,
  „endet auf“ (z. B. `@kunde.de`); alle oder eine der Bedingungen. Für ein bestimmtes Konto oder alle eigenen Konten.
- Aktionen: **Verschieben** in einen Ordner, **Weiterleiten** an eine Adresse (mit Anhängen, Antworten gehen an den
  ursprünglichen Absender), **in den Papierkorb**. Reihenfolge per ↑ ↓, „danach keine weiteren Regeln“.
- **Jetzt anwenden** auf Mails, die schon im Posteingang liegen – mit Vorschau, wie viele passen. Weitergeleitet wird
  dabei nie, nur verschoben bzw. gelöscht.
- **⚙ Regel** beim Lesen einer Mail legt eine Regel für diesen Absender an.
- Beim ersten Abruf eines Kontos werden keine Regeln angewendet (sonst würde z. B. eine Weiterleitung 90 Tage Post verschicken).
- Schutz vor Mail-Schleifen: automatische Mails (Abwesenheitsnotizen, Rückläufer, Massenmails) und schon von Postfach
  weitergeleitete Mails werden nie weitergeleitet, nie an die eigene Adresse, höchstens 50 Weiterleitungen pro Konto
  und Stunde. Treffer und Fehler (z. B. gelöschter Zielordner) stehen an der Regel.
- Regeln sieht nur ihr Besitzer – auch Admins nicht (sie verraten viel über die Mails eines Benutzers).

## [0.2.0] – 2026-11-23

### Neu
- **Neue Mails kommen sofort:** Pro Konto beobachtet ein Wächter den Posteingang per IMAP IDLE. Meldet der Server
  eine neue Mail, wird nur der Posteingang abgeglichen – meist in Sekunden statt erst beim nächsten Abruf. Kann ein
  Server kein IDLE, bleibt es beim regelmäßigen Abruf; unter **Konten** steht, welches Konto sofort benachrichtigt.
- **Browser-Benachrichtigung** bei neuer Mail im Posteingang (🔔 über der Liste oder unter **Mein Zugang**), solange
  Postfach in einem Tab oder im DSM-Fenster offen ist. Ein Klick öffnet die Mail. Braucht https (DSM-Fenster oder Reverse Proxy).
- **Löschen:** 🗑 bzw. Taste Entf legt die Mail in den Papierkorb, im Papierkorb wird endgültig gelöscht (mit Rückfrage).
  Danach öffnet sich die nächste Mail.
- **Verschieben** in einen anderen Ordner desselben Kontos. Funktioniert auch bei Servern ohne IMAP-MOVE.
- **Entwürfe:** Beim Schreiben wird alle 30 Sekunden (und beim Schließen) automatisch im Entwürfe-Ordner des Kontos
  gespeichert – auch in Outlook oder am Handy sichtbar. Entwürfe lassen sich mit „Weiter bearbeiten“ fortsetzen
  (mit Bcc und Anhängen), „Verwerfen“ löscht sie, nach dem Senden verschwindet der Entwurf von selbst.

### Verbessert
- Kommt eine neue Mail, während gerade abgerufen wird, wird direkt danach noch einmal abgeglichen – nichts geht verloren.

## [0.1.1] – 2026-11-23

### Behoben
- **App startete nicht, wenn Port 8790 schon belegt war** (z. B. vom Foto-Globus). Neuer Standard-Port ist **8810**.
- Ist der eingestellte Port beim Installieren oder Starten belegt, nimmt Postfach automatisch den nächsten freien
  Port (ab 8810), trägt ihn in `config.env` ein und schreibt einen Hinweis ins Protokoll. Die aktuelle Adresse der
  Paketquelle steht wie immer unter Verwaltung → System → Updates.

## [0.1.0] – 2026-11-23

Erste Version: **Lesen und Senden**.

### Mailkonten
- Beliebig viele IMAP-Konten pro Benutzer, SSL/TLS oder STARTTLS, eigener Postausgang (SMTP) pro Konto.
- Server-Vorschläge für bekannte Anbieter (Gmail, GMX, WEB.DE, Telekom, IONOS, STRATO, Posteo, mailbox.org, iCloud,
  Yahoo, freenet) mit Hinweisen zu App-Passwörtern; Verbindungstest vor dem Speichern.
- Passwörter verschlüsselt gespeichert (Schlüssel in eigener Datei, nicht in der Datenbank), nie an den Browser
  ausgeliefert, nicht in Sicherungen.
- Admins richten unter **Verwaltung → Mailkonten** Konten für ihre Benutzer ein, können deren Mails aber nicht lesen.
  Abschaltbar, dass Benutzer selbst Konten hinzufügen.

### Post
- Abruf aller Konten im Hintergrund (Standard alle 5 Minuten) oder per Knopf; Zwischenspeicher der letzten 90 Tage
  (pro Konto einstellbar), der Server bleibt führend.
- Gemeinsamer Posteingang aller Konten, alle Ordner (auch mit Umlauten), Rollen wie Gesendet und Papierkorb erkannt.
- Suche über alle Konten (Betreff, Absender, Empfänger, Text), Filter „Ungelesen“ und „Markiert“.
- Lesen von Text- und HTML-Mails: HTML bereinigt und abgeschottet angezeigt, externe Bilder blockiert bis „Bilder laden“,
  eingebettete Bilder direkt. Anhänge zum Herunterladen.
- Gelesen/ungelesen und Stern, auch am Server.
- Neue Mail, Antworten, Allen antworten, Weiterleiten (mit Original-Anhängen), Anhänge bis 25 MB, Kopie/Blindkopie,
  Signatur pro Konto; Ablage in „Gesendet“, Original wird als beantwortet markiert.
- Ungelesene im Reiter und im Fenstertitel, Aktualisierung jede Minute.

### Grundlage (wie bei den anderen Synology-Apps)
- SPK „noarch“ für Intel/AMD und ARM, Python 3.8 bis 3.13, keine nativen Bibliotheken.
- DSM-Fenster mit Single Sign-on, Anmeldung mit DSM-Konto (inkl. 2FA) oder eigenem Konto, Login-Sperre, CSRF-Schutz.
- Benutzerverwaltung, Firmenname und Logo, vier Designs, Handy und Desktop.
- Nächtliche Datensicherung in einen freigegebenen Ordner, Wiederherstellen per Klick, alte Sicherungen löschbar.
- Updates übers Paket-Zentrum (die App ist ihre eigene Paketquelle), Änderungsprotokoll mit CSV-Export, Port änderbar.

[0.9.0]: https://github.com/rinkelzz/postfach/releases/tag/v0.9.0
[0.8.1]: https://github.com/rinkelzz/postfach/releases/tag/v0.8.1
[0.8.0]: https://github.com/rinkelzz/postfach/releases/tag/v0.8.0
[0.7.0]: https://github.com/rinkelzz/postfach/releases/tag/v0.7.0
[0.6.1]: https://github.com/rinkelzz/postfach/releases/tag/v0.6.1
[0.6.0]: https://github.com/rinkelzz/postfach/releases/tag/v0.6.0
[0.5.2]: https://github.com/rinkelzz/postfach/releases/tag/v0.5.2
[0.5.1]: https://github.com/rinkelzz/postfach/releases/tag/v0.5.1
[0.5.0]: https://github.com/rinkelzz/postfach/releases/tag/v0.5.0
[0.4.0]: https://github.com/rinkelzz/postfach/releases/tag/v0.4.0
[0.3.1]: https://github.com/rinkelzz/postfach/releases/tag/v0.3.1
[0.3.0]: https://github.com/rinkelzz/postfach/releases/tag/v0.3.0
[0.2.0]: https://github.com/rinkelzz/postfach/releases/tag/v0.2.0
[0.1.1]: https://github.com/rinkelzz/postfach/releases/tag/v0.1.1
[0.1.0]: https://github.com/rinkelzz/postfach/releases/tag/v0.1.0
