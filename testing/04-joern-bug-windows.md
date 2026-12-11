# Bug Windows : `joern <chemin\vers\cpg.bin>` plante au démarrage

## À quoi sert `joern cpg.bin` ?

Avec Joern, l'analyse d'un dépôt se fait en deux étapes :

1. **`joern-parse mon-repo --out cpg.bin`** analyse le code source et enregistre le graphe
   (le CPG, *Code Property Graph*) dans le fichier `cpg.bin`. Ensuite, la commande s'arrête.
2. **`joern cpg.bin`** ouvre la console interactive de Joern avec ce graphe déjà chargé.
   C'est là qu'on l'interroge, par exemple :

   ```
   joern> cpg.method.name.l                      // toutes les fonctions
   joern> cpg.call.name("strcpy").location.l     // appels à strcpy
   joern> cpg.method.name("main").parameter.l    // paramètres de main
   ```

`joern cpg.bin` revient à lancer `joern`, puis à taper `importCpg("cpg.bin")` dans la console.

## Symptôme

Sous Windows, quand on passe à `joern` un chemin qui contient un dossier, le démarrage échoue :

```
PS C:\...\example> joern joern_out\cpg.bin
-- Error: ----------------------------------------------------------------------
211 |importCpg("joern_out\cpg.bin")
    |                    ^
    |                    invalid escape character
Exception in thread "main" java.lang.AssertionError: assertion failed: compilation error(s) for predef code - see error above ^^^
        at replpp.InteractiveShell$.run(InteractiveShell.scala:37)
        at io.joern.console.InteractiveShell.startInteractiveShell(BridgeBase.scala:305)
        ...
```

On obtient exactement la même erreur avec `joern joern_out\\cpg.bin` et `joern joern_out/cpg.bin`.

## Cause

Au lancement, Joern génère lui-même la ligne Scala `importCpg("<chemin>")`, puis la compile
et l'exécute dans la console.

1. L'argument est converti en `java.nio.file.Path`
   (`cpgToLoad: Option[Path]`, [BridgeBase.scala:34](console/src/main/scala/io/joern/console/BridgeBase.scala#L34)).
   Sous Windows, cette conversion remplace `/` et `\\` par un seul `\`. C'est pour cela que la
   forme saisie ne change rien.
2. Ce chemin est inséré tel quel dans la chaîne Scala
   ([BridgeBase.scala, `buildRunBeforeCode`](console/src/main/scala/io/joern/console/BridgeBase.scala#L263)).
   La fonction `escapeForWindows` n'échappe rien en mode interactif : elle ne le fait qu'en mode script.
3. Le code obtenu est `importCpg("joern_out\cpg.bin")`. Pour Scala, `\c` est une séquence
   d'échappement invalide, et la compilation échoue.

Un chemin sans `\`, comme `cpg.bin` seul, donne `importCpg("cpg.bin")`, qui est une chaîne valide :
dans ce cas, il n'y a pas d'erreur.

## Solutions sans recompiler Joern

**Option 1 : tout lancer depuis le même dossier (la plus simple).** Il faut se placer au-dessus
du dépôt et écrire le CPG dans ce dossier, pour qu'aucun chemin ne contienne de séparateur :

```
PS C:\...\example> joern-parse mon-repo --out cpg.bin
PS C:\...\example> joern cpg.bin
```

Si les CPG sont rangés dans un sous-dossier, il faut d'abord s'y placer (`cd joern_out`),
puis lancer `joern cpg.bin`.

**Option 2 : importer le CPG depuis la console.** Lancer `joern` sans argument, puis taper :

```
joern> importCpg("joern_out/cpg.bin")
```

Dans la console, le chemin n'est pas transformé : `/` fonctionne, et `"joern_out\\cpg.bin"` aussi.

## Correctif dans le code source

Fichier modifié : [console/src/main/scala/io/joern/console/BridgeBase.scala](console/src/main/scala/io/joern/console/BridgeBase.scala)

Les chemins insérés dans `importCpg("...")` et `openForInputPath("...")` sont maintenant
**toujours** échappés comme une chaîne Scala (`\` devient `\\`, et `"` devient `\"`), quel que soit le mode :

```scala
private def escapeStringLiteral(s: String): String =
  s.replace("\\", "\\\\").replace("\"", "\\\"")

// dans buildRunBeforeCode
config.cpgToLoad.foreach { cpgFile =>
  val path = escapeStringLiteral(cpgFile.toString)
  builder += s"""importCpg("$path")"""
}
config.forInputPath.foreach { name =>
  val path = escapeStringLiteral(name)
  builder += s"""openForInputPath("$path")""".stripMargin
}
```

Effets du changement :

- **Windows, mode interactif** : le bug est corrigé.
- **Windows, mode script** : aucun changement. `escapeForWindows` faisait déjà le même échappement.
- **Linux/macOS** : aucun changement pour les chemins habituels. Les chemins qui contiennent `\` ou `"` sont maintenant correctement échappés.
- Le reste du code exécuté au démarrage (`runBeforeCode`, `--runBefore`, options de scan) n'est pas modifié.

### Utiliser la version corrigée

Le `joern` installé sur le poste est une version déjà compilée : il ne contient pas ce correctif.
Pour en profiter, il faut recompiler Joern à partir de ce dépôt. Il faut d'abord installer `sbt`
et un JDK, et la première compilation prend du temps.

```
sbt stage
.\joern.bat joern_out\cpg.bin
```
