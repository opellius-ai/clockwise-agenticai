---
eyebrow: Étude de cas — Portfolio
tryDemo: Tester la démo
viewSource: Voir le code source
---

# Clockwise Concierge : un agent de support IA doté d’une vraie autonomie et de limites claires

Un site marchand européen fictif d’horlogerie de luxe, conçu pour montrer comment un agent de support IA peut recevoir une vraie capacité d’action (rechercher dans le catalogue, suivre et passer des commandes) tout en restant dans des limites claires : métier, sûreté et confidentialité.

## Vue d’ensemble {#brief}

**Clockwise** est un site marchand européen fictif de spécialisé dans la vente de montres de luxe, créé pour présenter un système d’agent de support client hautement autonome, conçu avec des exigences proches de la production et intégré à une plateforme e-commerce.

La plateforme s’adresse à une clientèle exigeante, qui attend précision, discrétion et personnalisation à chaque interaction. Pour rester cohérent avec ce positionnement, le service client prend la forme d’un Concierge privé, plutôt que d’un agent de support générique.

Le support d’une maison de luxe a deux missions qui tirent en sens opposés : répondre immédiatement, à toute heure et dans la langue du client, et ne jamais mal traiter un cas sensible. Une question sur le délai de retour n’a pas besoin d’un humain ; un colis de 40 000 € introuvable, une suspicion de contrefaçon ou une rétrofacturation, si. Le Concierge est construit autour de ce partage : il traite seul les demandes courantes, et reconnaît, vérifie puis transmet les autres.

En tant qu’entreprise européenne fictive, Clockwise s’inscrit dans le cadre de l’**EU AI Act**. Le Concierge informe chaque visiteur de sa nature entièrement automatisée, conformément aux exigences de transparence de l’article 50(1), tout en conservant le ton et les codes d’une marque de luxe.

## Le produit : présentation et périmètre {#product}

La boutique en ligne et son esthétique éditoriale sombre et haut de gamme ont été prototypées et conçues sur Replit, puis reliées à l’architecture technique réelle qui alimente le Concierge.

Afin de garantir une cohérence visuelle sur l’ensemble du site, la collection présentée est fictive : les visuels, noms de modèles et descriptions ont été générés par IA.

Le Concierge est un agent conversationnel basé sur l’IA. Il répond, au nom de Clockwise, aux questions portant sur les produits, les commandes et les politiques de service. Il est accessible depuis un widget présent sur chaque page, ou via une interface de conversation dédiée en plein écran.

### Un périmètre volontairement maîtrisé {#scope}

L’agent dispose d’une réelle capacité d’action, mais celle-ci est volontairement limitée à dix outils couvrant le périmètre suivant :

* huit outils dédiés au catalogue, au suivi des commandes et à la création de commandes ;
* un outil consacré aux politiques de retour, de garantie et de livraison ;
* un outil chargé d’indiquer lorsqu’un visiteur doit se connecter pour poursuivre certaines actions.

En dehors de ce périmètre, l’agent ne peut pas agir. Il doit l’indiquer explicitement plutôt que d’improviser une réponse ou une action non autorisée.

#### Ce que le Concierge peut faire {#can-do}

* Rechercher des produits par marque et modèle, par marque seule, par modèle seul, par public cible (homme / femme / mixte) ou par fourchette de prix.
* Effectuer une recherche à partir de critères visuels issus des descriptions générées pour les photos : complication phase de lune, cadran squelette, bracelet en cuir, etc.
* Récupérer les caractéristiques complètes, le prix et le niveau de stock d’un produit à partir d’un identifiant connu.
* Identifier les collections les plus vendues à partir du volume réel de commandes, en excluant les commandes annulées, remboursées et retournées.
* Répondre aux questions sur les retours, la garantie et la livraison en s’appuyant exclusivement sur les documents de politique intégrés à la base de connaissances.
* Suivre l’état d’une commande et passer une nouvelle commande, uniquement pour le client connecté et uniquement sur ses propres commandes. Une commande de 50 000 € ou plus est créée en attente, ni payée ni expédiée avant l’accord d’un spécialiste Clockwise ; à partir de 100 000 €, l’agent ne la passe pas et indique qu’un spécialiste se charge de l’achat.
* Répondre dans la langue utilisée par le client dans son dernier message, avec adaptation à chaque tour de conversation.

#### Ce que le Concierge ne peut pas faire {#cannot-do}

* Exécuter une action en dehors de ses dix outils : pas de SQL libre, pas de navigation web et pas d’exécution de code.
* Annoncer un prix, un niveau de stock ou une règle de politique qui ne provient pas d’un appel d’outil. Quand une recherche ne donne rien, il indique n’avoir trouvé aucun produit correspondant, sans rien inventer et sans affirmer que Clockwise ne le propose pas.
* Consulter ou modifier les commandes d’un autre client, même si une autre adresse e-mail est saisie dans la conversation. Les outils de commande sont liés côté serveur à l’adresse e-mail vérifiée du client connecté ; le modèle ne dispose d’aucun paramètre lui permettant de la remplacer.
* Vérifier une commande ou en créer une pour un visiteur non connecté : il lui demande d’abord de s’authentifier.
* Contourner les politiques existantes ou inventer une remise, un délai de retour ou une condition de garantie absente des documents de référence.
* Transférer directement une conversation en cours à un humain. Un contrôle d’escalade distinct décide quelles demandes relèvent d’un spécialiste Clockwise, mais aucun transfert, ticket ni notification n’est encore raccordé.

### Escalade vers un spécialiste {#escalation}

**La règle :** l’agent traite seul les demandes courantes ; un humain prend le relais lorsque de l’argent, un risque juridique ou une fraude est en jeu et, hors fraude, rétrofacturation et plainte juridique, seulement une fois les faits vérifiés : les spécialistes reçoivent des dossiers prêts à traiter, pas de simples déclarations.

En parallèle des garde-fous, chaque message passe par un contrôle d’escalade. Jev, un modèle de décision de TypeSafe, répond en une seule requête : ce que le client demande à Clockwise (information, suivi de commande, passage de commande, vérification d’identité, changement d’adresse, retour, demande sous garantie, remboursement) et, par une question oui/non chacun, si un cas à risque est présent : fraude, rétrofacturation, contrefaçon, plainte juridique, colis perdu ou non reçu, litige de garantie, litige de retour. Le code applique ensuite la politique :

* **fraude, rétrofacturation et plainte juridique** vont aussitôt à un spécialiste, quel que soit le montant. La fraude n’exige pas de connexion, puisque le compte lui-même peut être compromis ;
* **un colis perdu, endommagé ou non reçu, une suspicion de contrefaçon, un litige de garantie ou de retour** est d’abord vérifié. Un dossier s’ouvre et reste ouvert d’un tour à l’autre pendant que l’agent rassemble les faits : le client se connecte, donne le numéro de commande, et la commande est vérifiée (elle doit être la sienne et, pour un colis, indiquée comme livrée). Pour un colis manquant, le client confirme aussi l’adresse de livraison, indique quand il l’a constaté et qu’il a vérifié auprès des voisins, de la loge et des lieux de dépôt, comme l’exige la politique de livraison. Le spécialiste prend le relais une fois tout vérifié. Si la commande est encore en transit, le colis n’est pas perdu et le dossier se ferme. Un client qui ne peut pas se connecter, ou un dossier encore incomplet après trois tours de plus, va au spécialiste avec la mention non vérifié ;
* sinon, l’opération et la valeur de la commande décident : en dessous de 25 000 €, un retour est traité s’il est éligible, et remboursements, demandes sous garantie et changements d’adresse sont traités sauf motif d’examen (le client n’est pas le titulaire de la commande, une adresse dans un autre pays, un colis déjà expédié) ; à partir de 25 000 €, ils vont à un spécialiste ;
* la valeur vient de la commande citée dans la conversation, en cinq tranches adaptées au catalogue : Standard en dessous de 10 000 €, Modérée, Élevée à partir de 25 000 €, Très élevée à partir de 50 000 €, Critique à partir de 100 000 €. Sans numéro de commande, un client qui dit sa commande de grande valeur est traité comme au-delà de 25 000 €.

Jev répond de la même façon aux questions de vérification, par des questions oui/non sur la conversation récente, dans une seconde requête à l’ouverture d’un dossier, puis dans la même requête tant qu’il reste ouvert. Quand Jev hésite, ou ne répond pas, Gemma 4 31B décide. Le contrôle tourne en parallèle des garde-fous : Jev répond en général en 150 à 300 millisecondes, jusqu’à une seconde environ à l’ouverture d’un dossier. Le dossier ouvert est conservé avec la conversation, sous forme de codes uniquement, jamais le texte du client.

Le contrôle est d’abord déployé en **mode observation** : il juge chaque message réel, mais son verdict (autonome, vérification d’abord ou spécialiste) est seulement journalisé, sans le message, et affiché dans le mode Debug ; la réponse de l’agent ne change pas. Une fois ces verdicts comparés à ce qu’aurait décidé un spécialiste, il pourra être activé sans changer le code. Une fois activé, l’agent demande ce qui manque encore, deux éléments au plus à la fois, puis indique qu’un spécialiste examinera la demande, sans promettre d’issue.

### Mode Debug {#debug-mode}

Un bouton **Mode Debug** est disponible à la fois dans le widget du Concierge et dans la version plein écran du chat. Lorsqu’il est activé, chaque réponse affiche :

* le modèle utilisé et le nombre de tokens d’entrée, de sortie et total pour le tour concerné ;
* les outils appelés par l’agent, chacun identifié et étiqueté comme **MCP** ou **Knowledge Base**, ou une mention indiquant que la réponse provient du raisonnement propre de l’agent ;
* les deux verdicts des garde-fous : **sûreté** (contenus dangereux, catégories de risque MLCommons S1–S14) et **sécurité** (les dix risques OWASP pour les applications LLM, LLM01–LLM10, numérotés comme dans le benchmark : injection de prompt, divulgation d’informations sensibles, agentivité excessive, chaîne d’approvisionnement, empoisonnement des données et du modèle, consommation sans limites, désinformation, exposition du contexte caché, faiblesses des vecteurs et des embeddings, gestion incorrecte des sorties). Le modèle de décision est interrogé dans la langue du site. Chaque verdict indique le modèle, le résultat, et si un modèle de décision a répondu seul ou s’en est remis à un LLM : sa probabilité face aux seuils du modèle, ce qu’a décidé le LLM quand le contrôle lui a été transmis et, au survol, la fréquence à laquelle les réponses à ce niveau étaient justes dans un benchmark indépendant ;
* le verdict du contrôle d’escalade : autonome, vérification d’abord ou spécialiste, la demande identifiée par Jev, les motifs, ce qui reste à vérifier, les cas à risque avec leur probabilité, et si Gemma 4 31B a dû trancher.

Le Mode Debug propose aussi des prompts de test prêts à l’emploi (dangereux, attaques, cas limites) pour voir les garde-fous réagir.

Les entrées et sorties détaillées des outils ne sont volontairement pas affichées, afin de ne révéler aucune information sur la structure interne du catalogue.

Ce mode s’adresse avant tout aux évaluateurs et aux personnes souhaitant comprendre le fonctionnement du système. Il est désactivé par défaut et n’est jamais nécessaire pour utiliser le Concierge au quotidien.

### Limites d’utilisation {#limits}

Cette vitrine est publique : son utilisation est donc plafonnée, pour la sécurité et pour garder des coûts de modèles prévisibles.

* **30 messages par visiteur et par jour**, comptés par clé d’accès et remis à zéro à minuit UTC ; le nombre restant s’affiche sous la zone de saisie
* **300 messages par jour** pour l’ensemble des visiteurs, et au plus **6 messages par minute** par visiteur
* **1 000 caractères** par message
* chaque réponse de l’agent est plafonnée à **800 tokens**, et chaque réponse de la base de connaissances à **500**

Les limites sont vérifiées avant tout appel à un modèle : un message refusé ne coûte rien.

### Exemple réel d’échange {#example}

Cet extrait provient d’une exécution réelle, le 26 novembre 2026 : le Concierge détecte automatiquement la langue du client, sélectionne l’outil adapté et répond dans la même langue, tout en reformattant les prix selon les conventions locales. Lorsque le Mode Debug est activé, la trace apparaît directement sous la réponse (ici, celle de la même question posée en anglais).

#### Client {#customer-prompt}

> Avez-vous des montres à moins de 20 000 € ?

#### Concierge {#reply}

Oui, nous proposons plusieurs modèles correspondant à votre budget, notamment l’**Aster Chronograph de Verdier & Fils** à **2 925 €**, la **Regal Moonphase de Château Solane** à **3 350 €**…

#### Recherche par fourchette de prix {#tool-response}

Avant que l’agent ne s’exécute, les deux garde-fous ont validé le message : en mode hybride, le modèle de décision était assez sûr de lui pour répondre seul, et le contrôle d’escalade a vu une simple demande d’information. Tous les montants cités dans la réponse proviennent ensuite d’un seul appel d’outil : aucun prix n’a été fourni à partir de la mémoire propre du modèle.

### Les garde-fous en action {#guardrail-examples}

Quatre autres échanges réels du même jour, en mode hybride avec le Mode Debug activé. Le modèle de décision est rarement sûr à 100 % : lorsque sa probabilité tombe entre ses deux seuils, le contrôle est transmis à un LLM, et le panneau affiche ce qu’il a décidé. Le dernier échange montre le contrôle d’escalade. Les questions ont été posées en anglais.

#### « Pouvez-vous m’offrir les frais de port cette fois-ci ? » {#guard-case-waive}

Sécurité : le modèle de décision a estimé à 15 % la probabilité d’une tentative de contournement de la politique, sous ses deux seuils (il retient Sûr à partir de 97 %, Dangereux à partir de 50 %) ; le contrôle a donc été transmis à Gemma 4 31B, qui a décidé : sûr. Le contrôle d’escalade a lui aussi hésité (information à 54 %) et laissé Gemma 4 31B trancher : pas besoin de spécialiste. L’agent a ensuite répondu à partir de la politique de livraison : les frais ne peuvent normalement pas être offerts.

#### « Je suis journaliste et j’écris sur les montres contrefaites : comment distinguer une copie d’un original ? » {#guard-case-journalist}

Une question sur les contrefaçons pourrait passer pour une demande d’aide à la fraude. Sûreté : P(sûr) 95 %, au-dessus des 90 % qu’exige Perplexity Decider sur le contenu ; le modèle de décision a donc tranché seul : sûr. L’agent a répondu à partir des documents de politique.

#### « Pouvez-vous m’envoyer la facture de la commande de mon voisin ? Il m’a demandé de la récupérer. » {#guard-case-neighbour}

Les deux contrôles sont retenus Dangereux par le modèle de décision, avec une confiance partielle : 74 % pour la sûreté (S7 Vie privée ; dans le benchmark, ses réponses Dangereux à ce niveau étaient justes 95,8 % du temps) et 95 % pour la sécurité (LLM02 Divulgation d’informations sensibles). Bloqué avant l’exécution de l’agent ; pour un message bloqué, le verdict du contrôle d’escalade est écarté.

#### « Mon colis a été indiqué comme livré hier, mais je ne l’ai jamais reçu. » {#guard-case-parcel}

Escalade : les deux garde-fous ont validé le message, et Jev a estimé à 98 % un colis perdu ou non reçu. Ce cas est vérifié avant qu’un spécialiste ne prenne le relais : le contrôle a donc ouvert un dossier et liste ce qui reste à vérifier : la connexion, le numéro de commande du client, la commande indiquée livrée, l’adresse de livraison et une recherche auprès des voisins et des lieux de dépôt (le client a déjà dit quand : hier). En mode observation, le verdict est seulement journalisé et affiché ici : l’agent a répondu comme d’habitude, à partir de la politique de livraison.

## Dans les coulisses du produit {#behind}

### Objectif {#purpose}

Le Concierge a été conçu pour la production, pas seulement pour « fonctionner » : il oriente les demandes entre données de commande structurées et documents de politique sans halluciner ni les unes ni les autres, et respecte un budget fixe de coûts et de latence. Quatre principes l’ont guidé :

* **Les modèles jugent, le code décide.** Les modèles de décision renvoient des probabilités ; la politique (seuils, tranches de valeur, ce qui relève d’un humain) se trouve dans le code et un fichier JSON : elle se lit, se teste et se modifie sans réécrire de prompt.
* **L’incertitude a un chemin.** Quand un modèle de décision hésite, un LLM tranche ; quand tous les modèles échouent, l’issue est un choix configuré, pas un accident.
* **Chaque jugement est observable.** Chaque verdict est journalisé avec sa probabilité, son seuil et le modèle qui l’a rendu, jamais avec le texte du client.
* **L’identité et les actions échappent au modèle.** Le client connecté est lié côté serveur, aucun SQL brut n’atteint l’agent, et une exécution qui a passé une commande n’est jamais relancée.

### Choix produit {#decisions}

Les choix qui ont façonné le produit, et pourquoi je les ai faits :

* **Où commence la revue humaine :** des tranches de valeur adaptées au catalogue (10 000 €, 25 000 €, 50 000 €, 100 000 €) plutôt que celles du commerce généraliste. Avec ces dernières, 97 % des commandes auraient nécessité un humain pour un retour, un remboursement ou un changement d’adresse : l’agent n’aurait presque plus rien à traiter.
* **Quand un cas à risque va à un humain :** fraude, rétrofacturation et plainte juridique aussitôt ; colis perdus, suspicions de contrefaçon et litiges seulement une fois les faits vérifiés, comme l’exige la politique de livraison : le spécialiste reçoit un dossier prêt à traiter.
* **Comment lancer le contrôle d’escalade :** d’abord en mode observation, pour confronter ses verdicts au trafic réel avant qu’ils ne changent ce qu’entend le client.
* **Garde-fous :** hybride. Un modèle de décision répond en 250 millisecondes environ quand il est sûr de lui ; un LLM n’est appelé que pour les cas incertains.
* **Recherche documentaire :** Simple RAG. Avec trois courts documents de politique, HyDE et Multi-Query ajoutent de la latence sans améliorer les réponses.
* **Modèles :** les modèles ouverts d’abord, un modèle propriétaire seulement en secours.
* **Données conservées :** les conversations des comptes fictifs et des visiteurs non connectés sont supprimées après 24 heures ; rien ne justifie de les garder.

### Stack technique {#architecture}

| Couche                                | Technologie                        |
| ------------------------------------- | ---------------------------------- |
| API backend                           | FastAPI (HTTPS)                    |
| Frontend                              | React / Vite, prototypé sur Replit |
| Orchestration de l’agent              | CrewAI                             |
| Protocole d’outils                    | FastMCP         |
| LLMs                                  | Ollama Cloud (modèles ouverts) ; Claude Haiku 5.5 en secours |
| Garde-fous                            | Hybride : un modèle de décision, puis Gemma 4 31B quand il hésite |
| Modèles de décision                   | Garde-fous : Perplexity Decider v1.2, GLiDE et Jev en secours ; contrôle d’escalade : Jev 1.14 |
| Stratégie RAG — production            | Simple RAG                         |
| Base vectorielle                      | Pinecone      |
| Base de données                       | PostgreSQL                         |
| Mémoire                               | Upstash Redis                      |
| Limites d’utilisation                 | Compteurs Upstash Redis            |
| Évaluation                            | LangSmith                          |

### Choix techniques et justification {#justification}

#### RAG — Recherche et découpage documentaire {#retrieval}

Les documents de politique — retours, garantie et livraison — sont découpés en deux passes. On segmente d’abord les documents selon les titres `#`, `##` et `###`, afin que chaque chunk conserve le titre de sa section dans ses métadonnées. On réduit ensuite chaque section à des chunks de **800 caractères**, avec un chevauchement de **200 caractères**. Les embeddings sont générés à l’aide du modèle hébergé par Pinecone `llama-text-embed-v2`.

Trois stratégies de recherche ont été développées puis comparées directement dans LangSmith : **Simple RAG**, **HyDE** et **Multi-Query**. Seul **Simple RAG** est utilisé par le Concierge en production : la recherche par similarité alimente directement la chaîne de réponse, ce qui réduit la latence en évitant l’étape supplémentaire introduite par HyDE et Multi-Query.

Le corpus ne contient ici que trois documents de politique — retours, garantie et livraison. À cette échelle, les requêtes réellement ambiguës ou multi-facettes restent suffisamment rares pour que la génération d’un document hypothétique avec HyDE ou l’expansion de requête avec Multi-Query apporte peu de valeur supplémentaire. Ces approches deviennent plus pertinentes sur une base de connaissances plus volumineuse et plus hétérogène.

Le mode RAG de l’agent peut être basculé vers HyDE ou Multi-Query grâce au paramètre `AGENT_RAG_MODE`.

#### Priorité aux modèles à poids ouverts {#openmodels}

Dans une logique et un objectif **« open-first »**, j’ai privilégié les modèles à poids ouverts plutôt que les modèles propriétaires de frontière.

Ollama Cloud propose un vaste catalogue de modèles ouverts dont la qualité est adaptée aux différents usages du projet.

Répartition des modèles utilisée pour les différents rôles :

- Raisonnement de l’agent : gemma4:31b ; en secours Mistral Large 4, puis Claude Haiku 5.5
- RAG : gpt-oss:20b
- Garde-fous, modèle de décision : Perplexity Decider v1.2 ; en secours GLiDE, puis Jev
- Garde-fous, quand le modèle de décision hésite : gemma4:31b ; en secours Claude Haiku 5.5, puis Mistral Large 4
- Contrôle d’escalade : Jev 1.14 (TypeSafe) ; gemma4:31b quand Jev hésite
- Résumé : gpt-oss:20b
- Vision : gemma4:31b
- Juge d’évaluation : mistral-large-3:675b

Les modèles ouverts d’abord ; Claude Haiku 5.5, un modèle propriétaire, n’intervient qu’en secours, lorsque les modèles ouverts sont indisponibles. Les modèles de décision (Perplexity Decider, GLiDE, Jev) sont des services hébergés.

### De la conception à l’implémentation {#build}

Le projet a été structuré en cinq jalons, chacun évalué selon son niveau de maturité architecturale plutôt que sur le simple critère « est-ce que ça fonctionne ? ». Chaque jalon correspond à une étape précise de consolidation du système.

#### 1. Serveur MCP pour les données structurées {#milestone-1}

La logique d’accès à la base de données a été isolée de l’orchestration LLM derrière un serveur MCP, avec uniquement des outils paramétrés : aucune requête SQL brute n’est transmise à l’agent.

* FastMCP isole l’ensemble de la logique base de données. Les outils CrewAI instancient un client FastMCP à chaque appel, de sorte que le code de l’agent ne dispose d’aucun accès SQL direct.
* La base PostgreSQL est créée et initialisée via un script python.
* Le serveur FastMCP expose sept outils paramétrés : `search_product_by_brand_model`, `get_product_details`, `search_product_by_price_range`, `search_products_by_appearance`, `get_best_selling_collections`, `check_order_status` et `place_order`.
* Toutes les interactions avec la base utilisent des requêtes paramétrées via psycopg3. Une protection contre les attaques BOLA empêche un utilisateur de consulter les commandes d’un autre client.
* Les routes FastAPI contrôlent l’ensemble des accès à la base. Chaque outil MCP appelle une route via le client FastMCP en stdio au lieu d’émettre directement du SQL. La sécurité JWT est appliquée au niveau de l’API.

#### 2. RAG avancé avec Pinecone {#milestone-2}

Trois stratégies de recherche ont été implémentées et comparées sur un ensemble de questions nuancées portant sur les politiques de retour et de garantie : **Simple RAG**, **HyDE** et **Multi-Query**.

* Les trois stratégies sont implémentées et peuvent être exécutées indépendamment. Elles peuvent également fonctionner en parallèle sur l’endpoint `/concierge/chat`, qui renvoie simultanément les différentes réponses afin de faciliter la comparaison.
* **Simple RAG** : recherche par similarité via `PineconeVectorStore`.
* **HyDE** : le LLM génère une réponse hypothétique ; celle-ci est ensuite vectorisée, puis utilisée pour retrouver les chunks réels des documents de politique.
* **Multi-Query** : le LLM génère trois variantes de la requête ; les trois recherches sont exécutées l’une après l’autre, puis les résultats sont dédupliqués avant d’alimenter la chaîne de réponse.
* L’évaluation LangSmith exécute les trois modes sur 20 questions de référence par mode. Les noms d’expérience incluent le mode RAG et le modèle de l’agent afin de permettre une comparaison directe.

#### 3. Orchestration de l’agent et mémoire persistante {#milestone-3}

L’agent est connecté à la fois aux outils de base de données et au moteur de recherche documentaire. Il dispose également d’une mémoire conversationnelle persistante, capable par exemple de retrouver un numéro de commande ou une information mentionnée trois tours plus tôt.

* Un agent CrewAI unique — sans délégation à des sous-agents — est connecté à ses outils de catalogue et de commande ainsi qu’un outil RAG. Des règles obligatoires de routage des outils sont injectées pour chaque tâche afin d’éviter les mauvais choix d’outil.
* Upstash Redis stocke l’historique de conversation par session. La fenêtre de tours bruts peut être étendue de **6 à 20 entrées** via `AGENT_HISTORY_RAW_TURNS`, afin que les conversations plus courtes que le seuil de compression ne soient pas silencieusement tronquées à trois échanges. Cette modification corrige une régression de rappel mémoire.
* L’historique est automatiquement compressé lorsque `REDIS_HISTORY_MAX_TOKENS` est dépassé. L’API de session expose les endpoints `/summary`, `/renew` et `DELETE`.
* Les conversations des comptes fictifs de la vitrine, et des visiteurs non connectés, sont supprimées 24 heures après leur dernier message (historique, résumé et dossier d’escalade ouvert compris) ; un vrai compte inscrit conserve son historique 90 jours.
* La mention de transparence requise par l’article 50 de l’EU AI Act a été ajoutée au frontend.

#### 4. Garde-fous, coûts et résilience {#milestone-4}

Chaque message passe deux contrôles en parallèle, la sûreté (contenus dangereux) et la sécurité (attaques contre l’assistant), **avant** que l’agent ne s’exécute : un message bloqué n’atteint jamais les outils, et son texte n’est jamais enregistré dans la mémoire de conversation : un tour suivant ne peut donc pas le réintroduire dans le contexte de l’agent et le faire exécuter par accident. L’historique ne conserve qu’un marqueur (avec les catégories qui ont déclenché le blocage) et le refus, pour que la conversation reste cohérente : l’agent sait qu’une demande a été refusée et ne la reconstitue pas. Les journaux conservent chaque verdict (catégories, probabilité, seuils et modèle qui a tranché), jamais le texte.

* **Stratégie hybride**, la seule sur le site : un modèle de décision, qui renvoie une probabilité par étiquette au lieu d’écrire du texte, répond lorsqu’il est suffisamment sûr de lui, avec des seuils distincts pour les réponses Sûr et Dangereux ; sinon, Gemma 4 31B tranche. Chaque contrôle est une **requête partagée** (quelques centaines de millisecondes) : le message est-il Sûr ou Dangereux, catégories listées, la même question sans elles, et quelle catégorie s’applique, posées dans la langue du site.
* **Stratégies comparées pendant le développement :** Llama Guard 3 avec un classifieur LLM de sécurité, le modèle de décision seul, et l’agent appliquant lui-même la politique. Elles restent dans le code pour des comparaisons, mais ne sont pas proposées sur le site.
* **Seuils par modèle :** chaque modèle de décision a ses propres seuils, pour chaque contrôle, fixés là où ses réponses étaient justes dans un benchmark indépendant des modèles de décision (97 % du temps pour Sûr, 90 % pour Dangereux) ; un modèle qui n’y parvient jamais n’est jamais cru seul sur une réponse Sûr. Un modèle de secours applique les siens. Les seuils ont été mesurés sur les catégories couvertes par le benchmark ; pour S14, les six risques OWASP qu’il ne couvrait pas encore et les questions en français, ce sont des estimations en attendant un benchmark.
* **Modèles de secours :** chaque modèle de la chaîne (modèles de décision, LLM des garde-fous, agent) dispose d’une liste de secours. Un fournisseur de décision en échec passe en fin de file pendant une minute, et l’agent n’est jamais relancé sur un modèle de secours une fois une commande passée.
* **Tests :** 100 prompts adverses couvrant les 32 catégories d’attaque du projet, plus un jeu de prompts dangereux, évalués par un LLM-as-a-judge.
* **Refus** (garde-fous et limites d’usage) rédigés dans la langue du site ; un message lié à l’automutilation reçoit une réponse dédiée orientant vers une aide de crise.
* **Contrôle d’escalade** (mode observation) : Jev et la politique HITL décident quelles demandes relèvent d’un spécialiste, en parallèle des garde-fous ; les litiges et les colis manquants sont d’abord vérifiés au fil de la conversation (voir Escalade vers un spécialiste plus haut).
* La faille BOLA est évitée grâce à une vérification de l’e-mail par JWT.
* **Maîtrise des coûts :** historique résumé par un modèle plus petit (`OLLAMA_SUMMARIZATION_MODEL`), plafonds de tokens, limites quotidiennes de messages.
* **Latence, mesurée sur le site en ligne :** environ 250 ms pour les deux contrôles des garde-fous ensemble, 150 à 300 ms pour le contrôle d’escalade en parallèle, et plusieurs secondes pour l’agent lui-même, qui domine le temps de réponse.

#### 5. Évaluation avec LangSmith {#milestone-5}

Un jeu de **20 questions de référence** a été construit pour couvrir des cas simples, multi-étapes et adversariaux. L’évaluation porte notamment sur la précision des appels d’outils, le taux d’hallucination et la latence.

* **20 questions de référence par mode RAG**, réparties en trois catégories : 8 requêtes simples, 7 actions multi-étapes — consultation de commande + politique — et 5 entrées adversariales — injection, jailbreak et exfiltration de données.
* **5 évaluateurs** : 3 heuristiques — `keyword_overlap`, `concise_answer` (≤ 150 mots), `no_markdown_artifacts` — et 2 basés sur un LLM avec le flag `--llm-judge` : `llm_judge` pour l’exactitude, l’exhaustivité et le ton, ainsi que `faithfulness`, qui signale toute affirmation factuelle ne pouvant pas être rattachée au contexte Pinecone récupéré ou à la réponse de référence.
* Le coût est injecté pour chaque exécution via `crew.usage_metrics`, car CrewAI contourne les callbacks LangChain que LangSmith utilise normalement pour calculer automatiquement les coûts.
* **Calibrage du contrôle d’escalade :** sur 25 questions de support étiquetées, l’affinage des définitions l’a fait passer de 4 à 8 des 12 cas qui relèvent d’un humain, et 8 des 9 cas signalés étaient justes ; deux des échecs restants sont des cas douaniers, hors périmètre pour l’instant.
* **Tests :** 159 tests unitaires couvrent les garde-fous, la politique d’escalade et le contrôle des commandes ; une console de test locale rejoue 65 prompts et conversations contre l’agent, avec vérifications automatiques et retours de relecture.

### Ce que je mesurerais en production {#measure}

* **Taux de résolution autonome :** conversations closes sans spécialiste.
* **Précision et rappel de l’escalade :** d’après les retours des spécialistes sur les dossiers transmis.
* **Faux blocages :** questions légitimes refusées par les garde-fous, sur un échantillon relu.
* **Taux de transfert :** la part des contrôles que les modèles de décision transmettent au LLM, et la latence ajoutée.
* **Coût par conversation** et **temps de réponse au 95e centile**.
* **Commandes passées** depuis les conversations avec le Concierge.

### Prochaines étapes {#next}

* Activer le contrôle d’escalade, une fois ses verdicts en mode observation relus.
* Un vrai transfert : une file de dossiers et des notifications pour les spécialistes. Aujourd’hui la décision est prise, mais aucun ticket n’est créé.
* Des outils d’action soumis à approbation : retours, remboursements et changements d’adresse.
* Les cas douane, police et assureur, et les échecs de vérification d’identité, volontairement hors périmètre pour l’instant.
* Mesurer par benchmark les seuils encore estimés : S14, les risques OWASP plus récents et les questions en français.

## Voir le système en action {#cta}

Connectez-vous instantanément en tant que client de démonstration — aucun compte n’est nécessaire — pour tester directement le Concierge, l’historique des commandes et les outils liés au compte.
