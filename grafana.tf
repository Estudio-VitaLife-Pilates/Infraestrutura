locals {
  grafana_config_hash = sha256(join("", [
    file("${path.module}/grafana/provisioning/datasources/athena.yml"),
    file("${path.module}/grafana/provisioning/dashboards/dashboards.yml"),
    file("${path.module}/grafana/dashboards/pilates-home-office.json"),
    file("${path.module}/grafana/dashboards/pilates-atividade-fisica.json"),
  ]))

  grafana_user_data = <<-EOT
    #!/bin/bash
    set -euxo pipefail

    apt-get update
    apt-get install -y docker.io awscli curl

    systemctl enable --now docker

    mkdir -p /etc/grafana/provisioning/datasources
    mkdir -p /etc/grafana/provisioning/dashboards
    mkdir -p /var/lib/grafana/dashboards
    echo '${local.grafana_config_hash}' > /etc/grafana-config-hash

    aws s3 cp s3://${local.gold_bucket}/grafana/provisioning/datasources/athena.yml /etc/grafana/provisioning/datasources/athena.yml
    aws s3 cp s3://${local.gold_bucket}/grafana/provisioning/dashboards/dashboards.yml /etc/grafana/provisioning/dashboards/dashboards.yml
    aws s3 cp s3://${local.gold_bucket}/grafana/dashboards/pilates-home-office.json /var/lib/grafana/dashboards/pilates-home-office.json
    aws s3 cp s3://${local.gold_bucket}/grafana/dashboards/pilates-atividade-fisica.json /var/lib/grafana/dashboards/pilates-atividade-fisica.json

    docker pull grafana/grafana:latest
    docker rm -f grafana-pilates || true
    docker run -d --name grafana-pilates --restart unless-stopped -p 3000:3000 \
      -e GF_INSTALL_PLUGINS=grafana-athena-datasource \
      -e GF_SECURITY_ADMIN_PASSWORD='${var.grafana_admin_password}' \
      -v /etc/grafana/provisioning/datasources:/etc/grafana/provisioning/datasources:ro \
      -v /etc/grafana/provisioning/dashboards:/etc/grafana/provisioning/dashboards:ro \
      -v /var/lib/grafana/dashboards:/var/lib/grafana/dashboards:ro \
      grafana/grafana:latest

    for attempt in $(seq 1 30); do
      if curl -fsS http://localhost:3000/api/health >/tmp/grafana-health.json 2>/tmp/grafana-health.err; then
        cat /tmp/grafana-health.json
        break
      fi
      sleep 10
    done

    if ! curl -fsS http://localhost:3000/api/health >/dev/null 2>&1; then
      echo "Grafana nao respondeu em http://localhost:3000/api/health"
      docker ps -a
      docker logs grafana-pilates --tail 200 || true
    fi
  EOT
}

resource "aws_s3_object" "grafana_datasource" {
  bucket       = local.gold_bucket
  key          = "grafana/provisioning/datasources/athena.yml"
  source       = "${path.module}/grafana/provisioning/datasources/athena.yml"
  content_type = "text/yaml"
}

resource "aws_s3_object" "grafana_dashboards_provider" {
  bucket       = local.gold_bucket
  key          = "grafana/provisioning/dashboards/dashboards.yml"
  source       = "${path.module}/grafana/provisioning/dashboards/dashboards.yml"
  content_type = "text/yaml"
}

resource "aws_s3_object" "grafana_dashboard_home_office" {
  bucket       = local.gold_bucket
  key          = "grafana/dashboards/pilates-home-office.json"
  source       = "${path.module}/grafana/dashboards/pilates-home-office.json"
  content_type = "application/json"
}

resource "aws_s3_object" "grafana_dashboard_atividade_fisica" {
  bucket       = local.gold_bucket
  key          = "grafana/dashboards/pilates-atividade-fisica.json"
  source       = "${path.module}/grafana/dashboards/pilates-atividade-fisica.json"
  content_type = "application/json"
}

resource "aws_security_group" "sg_grafana" {
  name        = "${var.project_name}-sg-grafana"
  description = "Acesso HTTP ao Grafana"
  vpc_id      = aws_vpc.main.id

  ingress {
    description = "Grafana HTTP"
    from_port   = 3000
    to_port     = 3000
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "${var.project_name}-sg-grafana"
  }
}

resource "aws_instance" "grafana" {
  ami                         = var.ami_id
  instance_type               = "t3.small"
  subnet_id                   = aws_subnet.public.id
  user_data                   = local.grafana_user_data
  user_data_replace_on_change = true
  iam_instance_profile        = var.instance_profile_name
  key_name                    = "vockey"

  tags = {
    Name = "${var.project_name}-grafana"
  }

  ebs_block_device {
    device_name = "/dev/sda1"
    volume_size = 20
    volume_type = "gp3"
  }

  vpc_security_group_ids = [
    aws_security_group.sg_ssh_publico.id,
    aws_security_group.sg_grafana.id,
  ]

  lifecycle {
    create_before_destroy = true
  }

  depends_on = [
    aws_s3_object.grafana_datasource,
    aws_s3_object.grafana_dashboards_provider,
    aws_s3_object.grafana_dashboard_home_office,
    aws_s3_object.grafana_dashboard_atividade_fisica,
  ]
}
