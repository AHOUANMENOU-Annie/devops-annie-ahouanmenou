# Séance 6 : conducteur de la démonstration

Feuille de route de la séance, à garder ouverte à côté du terminal. Chaque étape donne la
commande à coller, ce qui doit apparaître à l'écran, et ce qu'il faut faire remarquer.
Les étudiants qui ont la stack sur leur poste suivent les mêmes commandes.

Prérequis : la stack de production tourne avec le nom de projet `demo`
(`docker compose -p demo -f compose.prod.yml up -d`), les images de la stack de monitoring
sont déjà téléchargées, et le dépôt est à jour (`git pull --no-rebase --no-edit cours main`).

Toutes les commandes se lancent depuis la racine du dépôt. `IP` désigne l'adresse du serveur
au projecteur, `localhost` sur un poste étudiant.

---

## 0. Vérifier le poste (2 min)

    bash seance-06/diagnostic.sh

À l'écran : toutes les lignes en `[ok]`, dont « réseau demo_default présent ».
Si la stack de production ne tourne pas : `docker compose -p demo -f compose.prod.yml up -d`.

## 1. Lancer la stack de monitoring (5 min)

    cd seance-06/monitoring
    docker compose -p monitoring -f compose.monitoring.yml up -d
    docker compose -p monitoring -f compose.monitoring.yml ps
    cd ../..

À l'écran : neuf conteneurs `Up`. Lire la liste à voix haute en donnant le rôle de chacun :
Prometheus collecte, Alertmanager notifie, Grafana affiche, node-exporter mesure l'hôte,
mysqld-exporter mesure MySQL, blackbox-exporter sonde les URL, Loki stocke les logs,
Fluent Bit les collecte, Mailpit reçoit les mails.

Faire remarquer : aucune image construite, aucun code écrit. La stack est décrite dans un
fichier Compose, comme la stack de production, et elle rejoint son réseau (`demo_default`)
pour atteindre `mysql` et `nginx` par leur nom.

## 2. Prometheus : ce qui est collecté (10 min)

Ouvrir http://IP:9090/targets

À l'écran : six cibles `UP` : prometheus, node, mysql, et trois sondes blackbox (products,
orders, nginx).

Faire remarquer : Prometheus va chercher les métriques lui-même, toutes les 15 secondes,
en appelant une URL `/metrics` sur chaque exporter. Cliquer sur l'une des cibles pour
montrer l'URL.

Ouvrir http://IP:9090/query et taper, une à une :

    mysql_up
    probe_success
    mysql_global_status_threads_connected
    rate(mysql_global_status_queries[1m])

À l'écran : `mysql_up` vaut 1, `probe_success` vaut 1 pour les trois sondes (onglet Graph pour
la courbe). Faire remarquer : une métrique est une valeur numérique horodatée avec des labels ;
`service="products"` est un label, posé par la configuration de Prometheus.

Ouvrir http://IP:9090/alerts

À l'écran : six règles, toutes `Inactive` (ou `HostLowDisk` en `Pending` sur une petite
machine). Ouvrir `seance-06/monitoring/prometheus/alerts.yml` dans l'éditeur : chaque règle
est une expression, une durée (`for`), une sévérité, un résumé.

## 3. Grafana : lire la stack d'un coup d'œil (10 min)

Ouvrir http://IP:3000 (admin / admin), menu Dashboards, dossier DevOps M1,
« DevOps M1 : stack de production ».

À l'écran, rangée du haut : quatre cases vertes `UP` (products, orders, nginx, MySQL), le
nombre de connexions MySQL, zéro alerte active. Dessous : les courbes de disponibilité, de
temps de réponse, de requêtes MySQL. Puis la rangée hôte : CPU, mémoire, disque.

Faire remarquer : tout ce qui est affiché vient de Prometheus, rien de Grafana lui-même.
Cliquer sur le titre d'un panneau, Edit, pour montrer la requête PromQL derrière.

Générer du trafic dans le terminal :

    for i in $(seq 1 20); do curl -s -o /dev/null -X POST http://localhost:8080/orders -H "Content-Type: application/json" -d '{"productId":1,"quantity":2}'; done
    curl -s http://localhost:8080/products/99

À l'écran, après 15 secondes : la courbe « Requêtes MySQL par seconde » monte.

## 4. Loki : les logs au même endroit (10 min)

Rester sur le dashboard, descendre à la rangée Logs.

À l'écran : le panneau « Tous les logs » montre les lignes de `products`, `orders`, `mysql`,
`nginx` mélangées, chacune avec son label `service`. Le panneau « WARN et ERROR » montre le
`product not found product=99` et son `404`.

Faire remarquer : ces lignes sont celles de `docker compose logs`, mais rassemblées,
étiquetées et interrogeables. Ouvrir `seance-06/monitoring/fluent-bit/fluent-bit.conf` :
Fluent Bit lit les fichiers de logs de Docker, lit les labels Compose que
`compose.prod.yml` fait inscrire dans chaque ligne, et envoie à Loki.

Suivre une requête de bout en bout :

    curl -s -X POST http://localhost:8080/orders -H "Content-Type: application/json" -H "X-Request-Id: salle-01" -d '{"productId":2,"quantity":3}'

Dans le dashboard, taper `salle-01` dans la case « Identifiant de requête » en haut.

À l'écran : panneau « Suivre une requête », trois ou quatre lignes, dans l'ordre : `orders`
reçoit le POST, `orders` appelle `products`, `products` répond, `orders` crée la commande.
Faire remarquer : c'est le `X-Request-Id` de la séance 5. C'est aussi, en miniature, ce que
font les traces (section 2 de la fiche) : relier les étapes d'une même requête entre
plusieurs services.

Menu Explore, source Loki, pour taper une requête LogQL à la main :

    {project="demo", service="orders"} |= "order created"

## 5. Alertmanager et Mailpit : avant l'incident (5 min)

Ouvrir http://IP:9093 : aucune alerte. Ouvrir http://IP:8025 : boîte vide.

Ouvrir `seance-06/monitoring/alertmanager/alertmanager.yml` : le serveur SMTP est Mailpit,
le destinataire `ops@devops-esgis.local`, et une règle d'inhibition dit : si `MysqlDown`
est active, taire `ServiceHealthDown`. Faire remarquer : quand la base tombe, tout tombe ;
on veut un mail sur la cause, pas six sur les conséquences.

## 6. L'incident (15 min)

Annoncer l'heure. Puis :

    docker compose -p demo -f compose.prod.yml stop mysql

T+0 : dans Grafana, rafraîchir. `MySQL` passe à `DOWN` rouge sous 15 secondes ; les trois
sondes passent à `DOWN` sous 30 secondes ; « Alertes actives » reste à 0.

T+0 : vérifier que l'application est bien cassée pour un utilisateur :

    curl -i http://localhost:8080/health/products
    curl -s -X POST http://localhost:8080/orders -H "Content-Type: application/json" -d '{"productId":1,"quantity":1}'

À l'écran : `503 {"status":"degraded"}` puis `502 {"error":"service products indisponible"}`.
Faire remarquer : `products` et `orders` tournent toujours (`docker compose -p demo -f compose.prod.yml ps`),
ils se déclarent dégradés parce que leur dépendance manque. C'est le healthcheck de la
séance 3 qui prend tout son sens.

T+0 : dans le panneau « WARN et ERROR » : `database unreachable, health degraded host=mysql
error="getaddrinfo ENOTFOUND mysql"` dans `products` et `orders`, puis les `503` et `502`.
Faire remarquer : le nom `mysql` a disparu du DNS du réseau avec le conteneur, d'où
`ENOTFOUND` et non `ECONNREFUSED`.

T+30 s : http://IP:9090/alerts, `MysqlDown` passe `Pending` puis `Firing`.

T+45 s environ : http://IP:9093, `MysqlDown` active. « Alertes actives » dans Grafana
passe à 1.

T+65 s environ : http://IP:8025, un mail `[FIRING] MysqlDown`. L'ouvrir et lire : nom,
sévérité, résumé, description, heure de début.

T+90 s : http://IP:9093, trois `ServiceHealthDown` apparaissent, marquées « inhibited »
(filtre : afficher les alertes inhibées). Faire remarquer : un seul mail est parti.

Laisser l'incident durer deux ou trois minutes pour que les courbes soient lisibles.

## 7. Le rétablissement (5 min)

    docker compose -p demo -f compose.prod.yml start mysql

T+15 s : `MySQL` repasse `UP`. T+30 s : les sondes repassent `UP`. Dans les logs de
`products` : `health check ok storage=mysql`. Faire remarquer : aucun redémarrage des
services, le pool de connexions se reconstruit seul (séance 5).

T+60 s environ : http://IP:8025, un mail `[RESOLVED] MysqlDown`.

Dans Grafana, régler la fenêtre de temps sur les 15 dernières minutes : la chronologie
complète de l'incident se lit sur les courbes. Faire une capture d'écran : elle sert de
pièce au post-mortem.

## 8. Le post-mortem (10 min)

Ouvrir `seance-06/incident/post-mortem-2026-12-18-mysql.md` et le lire section par
section avec la classe : résumé, impact, chronologie (avec les horodatages qu'on vient de
voir), détection, cause, rétablissement, ce qui a bien fonctionné, ce qui a manqué, actions.

Faire remarquer : aucun nom de personne, aucune faute. Le document répond à « comment le
système a-t-il permis cet incident et comment le rendre plus robuste ». Montrer le modèle
vierge `seance-06/incident/post-mortem-modele.md` : c'est celui du TP.

## 9. Trivy : la sécurité dans la pipeline (15 min)

Sur le projet de démonstration, remplacer la pipeline par celle à quatre stages :

    cp seance-06/ci/.gitlab-ci.yml .gitlab-ci.yml
    git add .gitlab-ci.yml
    git commit -m "ci: scanner les images avec trivy avant le deploiement"
    git push

Dans GitLab, Build, Pipelines : quatre stages, `scan:products` et `scan:orders` entre
`build` et `deploy`. Ouvrir le journal de `scan:products`.

À l'écran : Trivy télécharge sa base de vulnérabilités, analyse l'image, et affiche un
tableau : paquet, vulnérabilité, sévérité, version installée, version corrigée. Le job se
termine en orange (`allow_failure: true`) s'il trouve des vulnérabilités HIGH ou CRITICAL,
en vert sinon. Le rapport est téléchargeable dans les artefacts.

Faire remarquer : le scan porte sur l'image telle qu'elle sera déployée, système Alpine et
dépendances npm comprises. Montrer la ligne `allow_failure: true` dans le fichier : la
retirer rend le scan bloquant, et plus rien ne se déploie avec une vulnérabilité critique.
Discuter : qu'est-ce qu'on bloque ? Une CVE critique sans correctif disponible bloquerait
tout le monde ; une équipe choisit son seuil et ses exceptions.

Rappeler ce qui est déjà en place depuis les séances précédentes : `USER node` dans le
Dockerfile, MySQL sans port publié, variables masquées, runner bridé. Le scan s'ajoute à
ces règles, il ne les remplace pas.

## 10. Arrêter proprement (2 min)

    docker compose -p monitoring -f seance-06/monitoring/compose.monitoring.yml down

Les volumes restent : au prochain `up`, Grafana retrouve ses dashboards et Prometheus
son historique. `down -v` pour tout effacer.

---

Durée totale indicative : 1 h 30 de démonstration, pour 1 h de concepts (fiche, sections
1 à 4) et 30 minutes de marge.
