# Post-mortem : arrêt de MySQL sur la stack de production

| | |
|---|---|
| Date | 2026-12-18 |
| Durée | 20:16:51 à 20:18:47 (1 min 56 s) |
| Sévérité | critique |
| Rédigé par | l'équipe DevOps M1 |
| Statut | clos |

## Résumé

Le conteneur MySQL de la stack de production s'est arrêté. Les deux services, `products` et
`orders`, sont restés en vie mais ont répondu `503 degraded` sur leur healthcheck et `500`
ou `502` sur toute requête nécessitant la base. L'alerte `MysqlDown` est partie 49 secondes
après l'arrêt, le mail a été reçu à 64 secondes. Le redémarrage du conteneur a rétabli le
service en 15 secondes, sans intervention sur les services applicatifs.

## Impact

- Fonctionnalités touchées : catalogue (`GET /products`), création et consultation de commandes.
- Utilisateurs touchés : tous, pendant toute la durée.
- Durée d'indisponibilité : 1 min 56 s.
- Données perdues ou corrompues : aucune. Le volume `mysql_data` est intact ; les commandes
  créées avant l'incident sont présentes après.

## Chronologie

| Heure | Événement | Source |
|---|---|---|
| 20:16:51 | `docker compose stop mysql` : le conteneur s'arrête | terminal |
| 20:17:00 | `mysql_up` passe à 0 au scrape suivant | Prometheus |
| 20:17:05 | Sondes `/health/products` et `/health/orders` en échec (`probe_success` = 0) | Prometheus, dashboard |
| 20:17:05 | `products` : `database unreachable, health degraded host=mysql error="getaddrinfo ENOTFOUND mysql"` | Loki, logs products |
| 20:17:05 | `orders` : même message, puis `POST /orders 502` sur chaque commande | Loki, logs orders |
| 20:17:21 | `MysqlDown` passe `Pending` (règle `for: 30s`) | Prometheus alerts |
| 20:17:40 | `MysqlDown` passe `Firing`, transmise à Alertmanager | Prometheus, Alertmanager |
| 20:17:55 | Mail `[FIRING] MysqlDown` reçu | Mailpit |
| 20:18:05 | `ServiceHealthDown` (products, orders, nginx) en `Firing`, inhibées par `MysqlDown` | Alertmanager |
| 20:18:47 | `docker compose start mysql` | terminal |
| 20:19:00 | `mysql_up` revient à 1 ; `products` : `health check ok storage=mysql` | Prometheus, Loki |
| 20:19:05 | Sondes `/health` à nouveau en succès | dashboard |
| 20:19:52 | Mail `[RESOLVED] MysqlDown` reçu | Mailpit |

## Détection

Par l'alerte `MysqlDown`, 49 secondes après le début, et par le mail 15 secondes plus tard.
Sans la stack de monitoring, la détection aurait dépendu d'un utilisateur qui se plaint ou
d'un `curl` fait par hasard.

## Cause

Cause technique : arrêt du conteneur `mysql` (provoqué volontairement pour la séance ; en
situation réelle, un manque de mémoire, un disque plein ou une mise à jour sont les causes
courantes du même symptôme).

Ce qui l'a rendue possible : la stack repose sur une seule instance MySQL, sans réplica.
Tout arrêt de ce conteneur, quelle qu'en soit la raison, rend l'application entière
indisponible. `restart: unless-stopped` ne relance pas un conteneur arrêté volontairement ;
il aurait relancé un conteneur tombé sur une erreur.

## Rétablissement

`docker compose start mysql`. Les services `products` et `orders` n'ont pas eu besoin d'être
redémarrés : leur pool de connexions se reconstruit à la première requête réussie, et leur
healthcheck repasse à `ok` seul. Le rétablissement a pris 15 secondes.

## Ce qui a bien fonctionné

- Les services ont dit la vérité : `503 degraded` au lieu de `200`, ce qui a permis aux sondes
  de voir la panne.
- Une seule alerte racine, `MysqlDown`, un seul mail. Les alertes de conséquence ont été
  inhibées.
- Les logs des deux services, avec le même message et le même horodatage, ont désigné MySQL
  sans ambiguïté.
- Les données ont survécu grâce au volume nommé.

## Ce qui a manqué ou ralenti

- Aucune alerte avant la panne : rien ne surveillait la mémoire ou le disque du conteneur
  MySQL lui-même.
- Le rétablissement a demandé une action humaine. Pour un arrêt sur erreur, `restart`
  aurait suffi ; pour un arrêt volontaire ou un conteneur bloqué, non.
- Les requêtes `POST /orders` reçues pendant l'incident ont été perdues pour l'utilisateur,
  qui a vu un `502` sans message utile.

## Actions

| Action | Type | Priorité |
|---|---|---|
| Ajouter une règle d'alerte sur la mémoire et le disque disponibles pour le conteneur MySQL | détecter plus vite | haute |
| Documenter la procédure de rétablissement (`start mysql`, puis vérifier `/health`) dans le README | rétablir plus vite | haute |
| Retourner un message explicite aux clients d'`orders` pendant une indisponibilité de la base | limiter l'impact | moyenne |
| Étudier un réplica MySQL ou une base managée pour la production réelle | prévenir | basse |

## Leçons

Un service qui déclare sa propre santé et des logs qui nomment la dépendance manquante
valent plus qu'un dashboard sophistiqué : ce sont eux qui ont rendu l'incident lisible en
moins d'une minute.
